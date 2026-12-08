"""gui/pages/transcoder/codec.py - Codec Cruncher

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

from PySide6.QtCore import Property, Signal, Slot

from core import encoders as enc
from core import ffmpeg as ff
from core.i18n import Labels, t
from core.media_notes import human_bytes, human_rate
from core.ops import codec as co
from core.queue_manager import TaskContext
from core.tools import ToolId
from gui.kit import common
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Job, Page, SaveBox
from gui.kit.sound_options import SoundOptions
from gui.kit.var import BooleanVar, StringVar

CONTAINERS = ("auto", "mp4", "mkv", "mov", "webm")

#: the queue's name for a test encode (its result is shown on the page, not in a dialog)
SAMPLE_JOB = "Codec Cruncher (test)"

#: how co.AUDIO is shown (in the current language)
AUDIO_LABELS = Labels("codec.audio", {k: v.label for k, v in co.AUDIO.items()})


class CodecCruncherPage(Page):
    TOOL = ToolId.CODEC_CRUNCHER

    shownChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._info: ff.MediaInfo | None = None
        self._about = ""
        self._sample_text = ""
        self._sample_busy = False
        self.src_row = FileBox(on_change=self._source_changed, describe=False)
        self.src_var = self.src_row.var
        self.copy_video = BooleanVar(False)
        self.encoder = EncoderBox(
            codecs=("h264", "hevc", "av1", "vp9", "prores", "dnxhr", "ffv1"),
            on_change=self._update_ext,
        )
        self.container_var = StringVar("auto")
        self.sound = SoundOptions()
        self.audio_var = StringVar(AUDIO_LABELS["aac256"])
        self.keep_all = BooleanVar(True)
        self.out_row = SaveBox(
            suggest=lambda: self.suggest_output(self.src_row.path, "encoded", self._ext())
        )
        self.out_var = self.out_row.var
        self.sample_job = Job(self.cancel_render)
        for var in (self.copy_video, self.container_var):
            var.trace_add("write", lambda *_: self._update_ext())
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_containers(self) -> list[str]:
        return list(CONTAINERS)

    def _g_audio(self) -> list[str]:
        return list(AUDIO_LABELS.values())

    def _g_about(self) -> str:
        return self._about

    def _g_sample(self) -> str:
        return self._sample_text

    def _g_sample_busy(self) -> bool:
        return self._sample_busy

    containerChoices = Property("QVariantList", _g_containers, constant=True)  # type: ignore[assignment]
    audioChoices = Property("QVariantList", _g_audio, constant=True)  # type: ignore[assignment]
    about = Property(str, _g_about, notify=shownChanged)  # type: ignore[assignment]
    sampleText = Property(str, _g_sample, notify=shownChanged)  # type: ignore[assignment]
    sampleBusy = Property(bool, _g_sample_busy, notify=shownChanged)  # type: ignore[assignment]

    # ────────────────────────────────────────────────────────────────────────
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
            self._about = t(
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
        else:
            self._about = ""
        self.shownChanged.emit()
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
            self.log_line("  " + note)
        self.log_line(
            t("codec.encoding_with_label_container", label=label, container=container.upper())
        )
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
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
    @Slot()
    def sample(self) -> None:
        """Encode a few seconds from the middle with these settings, then say how big
        the whole file will be and how long it will take (a second press cancels)."""
        if self.sample_job.busy:
            self.sample_job.cancel()
            return
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        self._info = info
        container = self._container()
        sound, venc = self._encodes(container)
        start, length = co.sample_window(info.duration)
        self._sample_text, self._sample_busy = t("codec.testing", seconds=round(length)), True
        self.shownChanged.emit()

        def work(ctx: TaskContext) -> None:
            out = os.path.join(ctx.tempdir(), "test." + container)
            cmd, _notes = co.crunch_cmd(
                src, out, info, venc, sound, container, window=(start, length)
            )
            est = co.run_sample(ctx, cmd, length, info.duration)
            self.call_ui(self._show_sample, est, info.size)

        self.run_worker(
            work, on_done=self._sample_done, btn=self.sample_job, inputs=[src], name=SAMPLE_JOB
        )

    def _sample_done(self, rc: int) -> None:
        if rc != 0:
            self._sample_text, self._sample_busy = "", False
            self.shownChanged.emit()
            self.show_result(rc)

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
        self._sample_text, self._sample_busy = text, False
        self.shownChanged.emit()
        self.log_line(text)

    @staticmethod
    def _rough_time(seconds: float) -> str:
        """ "40 seconds", "12 minutes", "1.5 hours"."""
        if seconds < 90:
            return t("codec.n_seconds", n=max(2, round(seconds)))
        if seconds < 90 * 60:
            return t("codec.n_minutes", n=round(seconds / 60))
        return t("codec.n_hours", n=f"{seconds / 3600:.1f}")
