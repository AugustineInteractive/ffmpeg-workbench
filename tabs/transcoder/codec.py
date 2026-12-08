"""
tabs/transcoder/codec.py  -  Codec Cruncher

Re-encode a video with any codec - H.264, HEVC, AV1, VP9, ProRes, DNxHR,
FFV1 - on the GPU when available, at a chosen quality and speed.  The
container follows the codec (or your choice when it can hold it), every
audio track and subtitle can be kept (5.1 / 7.1 kept or mixed down to stereo,
AC-3 / DTS passed through untouched when asked), HDR is kept for 10-bit HEVC/AV1
and tone-mapped for 8-bit outputs.  "Test 10 seconds first" encodes a piece from
the middle with the same settings and says how big the whole file will be and
how long it will take.
"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from core import encoders as enc
from core import ffmpeg as ff
from core.i18n import Labels, t
from core.media_notes import human_bytes, human_rate
from core.ops import codec as co
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, BaseTab
from tabs.kit.sound_options import SoundOptions
from tabs.widgets import EncoderPanel, FileRow, save_section, scroll_body

if TYPE_CHECKING:
    from core.queue_manager import TaskContext

CONTAINERS = ("auto", "mp4", "mkv", "mov", "webm")

#: the queue's name for a test encode (its result is shown on the page, not in a dialog)
SAMPLE_JOB = "Codec Cruncher (test)"


#: how co.AUDIO is shown (in the current language)
AUDIO_LABELS = Labels("codec.audio", {k: v.label for k, v in co.AUDIO.items()})


class CodecCruncherTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._info: ff.MediaInfo | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        self.make_header(self, t("tab.codec_cruncher"), t("codec.desc_subtitle"), icon="🔩")
        body = scroll_body(self)
        self.src_row = FileRow(body, t("common.source_file"), on_change=self._source_changed)
        self.src_row.pack(fill="x", padx=px(20), pady=px(10, 2))
        self.src_var = self.src_row.var
        self.info_lbl = tk.Label(body, text="", fg=CLR["fgdim"], anchor="w")
        self.info_lbl.pack(fill="x", padx=px(20))

        vc = tk.LabelFrame(body, text=t("section.video_codec"), padx=px(12), pady=px(8))
        vc.pack(fill="x", padx=px(20), pady=px(5))
        self.copy_video = tk.BooleanVar(value=False)
        tk.Checkbutton(
            vc,
            text=t("codec.copy_the_video_as_it_is_only"),
            variable=self.copy_video,
            command=self._update_ext,
        ).pack(anchor="w")
        self.encoder = EncoderPanel(
            vc,
            codecs=("h264", "hevc", "av1", "vp9", "prores", "dnxhr", "ffv1"),
            on_change=self._update_ext,
        )
        self.encoder.pack(anchor="w", pady=px(4, 0))
        r = tk.Frame(vc)
        r.pack(anchor="w", pady=px(6, 0))
        tk.Label(r, text=t("screen_recorder.container")).pack(side="left")
        self.container_var = tk.StringVar(value="auto")
        cb = ttk.Combobox(
            r, textvariable=self.container_var, values=list(CONTAINERS), state="readonly", width=8
        )
        cb.pack(side="left", padx=px(6))
        cb.bind("<<ComboboxSelected>>", lambda _e: self._update_ext())
        tk.Label(r, text=t("codec.auto_the_usual_one_for_the_codec"), fg=CLR["fgdim"]).pack(
            side="left"
        )

        ac = tk.LabelFrame(body, text=t("section.audio_codec"), padx=px(12), pady=px(8))
        ac.pack(fill="x", padx=px(20), pady=px(5))
        self.sound = SoundOptions(ac)  # under the codec's row
        self.sound.pack(side="bottom", fill="x", pady=px(6, 0))
        self.audio_var = tk.StringVar(value=AUDIO_LABELS["aac256"])
        ttk.Combobox(
            ac,
            textvariable=self.audio_var,
            values=list(AUDIO_LABELS.values()),
            state="readonly",
            width=24,
        ).pack(side="left")
        self.keep_all = tk.BooleanVar(value=True)
        tk.Checkbutton(
            ac, text=t("codec.keep_every_audio_track_and_the_subtitles"), variable=self.keep_all
        ).pack(side="left", padx=px(12))

        self.out_row = save_section(
            body,
            t("common.output_file"),
            suggest=lambda: self.suggest_output(self.src_row.path, "encoded", self._ext()),
        )
        self.out_var = self.out_row.var
        self.btn_render = self.make_render_btn(body, t("codec.btn_encode"), self._render, width=28)
        self.btn_render.pack(pady=px(8))
        self._build_sample(body)
        self.console = self.make_console_block(body, height=7)

    def _build_sample(self, body: tk.Frame) -> None:
        """The test-encode button and what it found."""
        self.btn_sample = tk.Button(
            body, text=t("codec.test_first"), relief="flat", cursor="hand2", command=self._sample
        )
        self.btn_sample.pack()
        self.sample_lbl = tk.Label(
            body, text="", fg=CLR["accent"], justify="center", wraplength=px(700)
        )
        self.sample_lbl.pack(pady=px(2, 6))

    def _codec(self) -> str:
        if self.copy_video.get() and self._info is not None and self._info.has_video:
            return {"dnxhd": "dnxhr"}.get(
                self._info.require_video().codec, self._info.require_video().codec
            )
        return self.encoder.codec

    def _container(self) -> str:
        return co.container_for(self._codec(), self.container_var.get())

    def _ext(self) -> str:
        return "." + self._container()

    def _update_ext(self, *_a: object) -> None:
        if not hasattr(self, "out_row"):  # called while the page is still being built
            return
        out = self.out_row.path
        if out and self.src_row.path:
            want = self._ext()
            if not out.lower().endswith(want):
                self.out_row.set(os.path.splitext(out)[0] + want)

    def _source_changed(self, path: str) -> None:
        self._info = info = ff.try_probe(path)
        if info is not None and info.has_video:
            v = info.require_video()
            self.info_lbl.config(
                text=t(
                    "codec.duration_codec_width_height_fps_3g_fps",
                    duration=ff.format_time(info.duration),
                    codec=v.codec,
                    width=v.width,
                    height=v.height,
                    fps=v.fps,
                    pix_fmt=v.pix_fmt,
                    value="  ·  HDR" if v.is_hdr else "",
                    value2=len([s for s in info.streams if s.type == "audio"]),
                )
            )
        else:
            self.info_lbl.config(text="")
        self.sound.show_source(info)
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "encoded", self._ext()))
        else:
            self._update_ext()

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        self._info = info
        container = self._container()
        out = self.out_row.path or self.suggest_output(src, "encoded", "." + container)
        if os.path.splitext(out)[1].lower() != "." + container:
            out = os.path.splitext(out)[0] + "." + container
        out = self.confirm_output(out, [src], default_ext="." + container)
        if not out:
            return
        self.out_row.set(out)
        sound, venc = self._encodes(container)
        cmd, notes = co.crunch_cmd(src, out, info, venc, sound, container)
        label = "copy" if venc is None else venc.label
        for note in notes:
            self.log(self.console, "  " + note)
        self.log(
            self.console,
            t("codec.encoding_with_label_container", label=label, container=container.upper()),
        )
        self.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self.btn_render,
            duration=info.duration or None,
            output=out,
            inputs=[src],
            name="Codec Cruncher",
        )

    def _encodes(self, container: str) -> tuple[co.Sound, enc.VideoEncode | None]:
        """(the sound, the video encode - None to copy) the page is set to."""
        sound = co.Sound(
            key=AUDIO_LABELS.code_of(self.audio_var.get(), "aac256"),
            keep_all=self.keep_all.get(),
            surround=self.sound.choice(),
            passthrough=self.sound.pass_through(),
        )
        venc = None if self.copy_video.get() else self.encoder.video_encode(container)
        return sound, venc

    # ── Test encode ───────────────────────────────────────────────────
    def _sample(self) -> None:
        """Encode a few seconds from the middle with these settings, then say how big
        the whole file will be and how long it will take."""
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        self._info = info
        container = self._container()
        sound, venc = self._encodes(container)
        start, length = co.sample_window(info.duration)
        self.sample_lbl.config(text=t("codec.testing", seconds=round(length)), fg=CLR["fgdim"])

        def work(_p: object, _c: object, ctx: TaskContext) -> int:
            out = os.path.join(ctx.tempdir(), "test." + container)
            cmd, _notes = co.crunch_cmd(
                src, out, info, venc, sound, container, window=(start, length)
            )
            est = co.run_sample(ctx, cmd, length, info.duration)
            self.call_ui(self._show_sample, est, info.size)
            return 0

        common.queue_job(
            self,
            common.Job(name=SAMPLE_JOB, out="", work=work, duration=length, inputs=[src]),
            btn=self.btn_sample,
            console=self.console,
        )

    def _show_sample(self, est: co.Estimate, original: int) -> None:
        text = t(
            "codec.test_result",
            seconds=round(est.sample_seconds),
            rate=human_rate(est.kbps * 1000),
            size=human_bytes(est.size_bytes),
            time=self._rough_time(est.encode_seconds),
        )
        if original:
            text += "  " + t("codec.of_the_original", percent=est.size_bytes / original * 100)
        self.sample_lbl.config(text=text, fg=CLR["accent"])
        self.log(self.console, text)

    @staticmethod
    def _rough_time(seconds: float) -> str:
        """ "40 seconds", "12 minutes", "1.5 hours"."""
        if seconds < 90:
            return t("codec.n_seconds", n=max(2, round(seconds)))
        if seconds < 90 * 60:
            return t("codec.n_minutes", n=round(seconds / 60))
        return t("codec.n_hours", n=f"{seconds / 3600:.1f}")

    def show_result(self, returncode: int, out_path: str = "") -> None:
        task = getattr(self, "last_task", None)
        if returncode == 0 and task is not None and task.name == SAMPLE_JOB:
            return  # a test encode: its result is on the page
        super().show_result(returncode, out_path)
