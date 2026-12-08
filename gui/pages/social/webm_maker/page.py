"""WebM Maker: the page - the source, the Simple and Advanced tabs (simple.py,
boxes.py, resolution.py), and the encode they make, queued with its progress
and result."""

from __future__ import annotations

import os
from functools import partial
from typing import ClassVar

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import tasks
from core.i18n import t, t_or
from core.ops import webm
from core.queue_manager import Hooks
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.time_fields import Span
from gui.kit.var import StringVar
from gui.pages.social.webm_maker.boxes import CodecBox, ExtrasBox, SoundBox, TargetBox
from gui.pages.social.webm_maker.resolution import ResolutionBox
from gui.pages.social.webm_maker.shared import Loaded
from gui.pages.social.webm_maker.simple import SimplePanel


class WebMPage(Page):
    TOOL = ToolId.WEBM_MAKER
    stateChanged = Signal()

    #: the names 1.4 recipes saved these settings under (before they moved into boxes)
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "simple.profile": "simple_profile_var",
        "simple.music": "simple_music_var",
        "simple.trim.start.var": "simple_trim.start.var",
        "simple.trim.end.var": "simple_trim.end.var",
        "target.limit_on": "size_limit_enabled_var",
        "target.size_mb": "size_limit_var",
        "target.crf": "crf_var",
        "target.quality": "quality_var",
        "codec.codec": "codec_var",
        "codec.two_pass": "twopass_var",
        "sound.codec": "audio_codec_var",
        "sound.bitrate": "audio_br_var",
        "res.use_source": "use_source_res_var",
        "res.lock": "lock_ar_var",
        "res.w.var": "res_w_var",
        "res.w.typed": "res_w_entry_var",
        "res.h.var": "res_h_var",
        "res.h.typed": "res_h_entry_var",
        "extras.fps": "fps_var",
        "extras.pixfmt._text": "pixfmt._text",
        "extras.strip_meta": "strip_meta_var",
        "extras.loop": "loop_var",
        "extras.tile_cols": "tile_col_var",
        "extras.row_mt": "rowmt_var",
    }

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.loaded = Loaded()  # what the source turned out to be
        self._mode_now = "simple"
        self._info_text, self._info_bad = t("common.no_file_loaded"), False
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, describe=False, on_change=self._source_changed)
        self.simple = SimplePanel(self.loaded, lambda: self.src_row.path)
        self.target = TargetBox(self.loaded, self._audio_kbps)
        self.codec = CodecBox()
        self.sound = SoundBox(self.target.update_budget)
        self.res = ResolutionBox(self.loaded)
        self.trim = Span(
            end_hint=t_or("hint.empty_to_the_end", "(empty = to the end)"),
            source=lambda: self.src_row.path,
        )
        self.extras = ExtrasBox()
        self.out_row = SaveBox(ext=".webm", suggest=self._suggest_out)
        self.out_var = self.out_row.var
        self.status_var = StringVar(t_or("webm_maker.ready", "Ready."))
        self.main_action = self._start_render

    def _say(self, msg: str) -> None:
        self.log_line(msg)

    def _audio_kbps(self) -> int:
        """The sound's bitrate for the size budget (0 until its box is made)."""
        sound = getattr(self, "sound", None)
        return sound.kbps() if sound is not None else 0

    # what the QML shows ────────────────────────────────────────────────────
    def _g_mode(self) -> str:
        return self._mode_now

    def _g_info(self) -> str:
        return self._info_text

    def _g_info_bad(self) -> bool:
        return self._info_bad

    def _g_button(self) -> str:
        return t("webm_maker.encode_mode", mode=self._mode_now.title()).replace("▶", "").strip()

    mode = Property(str, _g_mode, notify=stateChanged)  # type: ignore[assignment]
    sourceInfo = Property(str, _g_info, notify=stateChanged)  # type: ignore[assignment]
    sourceBad = Property(bool, _g_info_bad, notify=stateChanged)  # type: ignore[assignment]
    buttonText = Property(str, _g_button, notify=stateChanged)  # type: ignore[assignment]

    @Slot(str)
    def set_mode(self, mode: str) -> None:
        self._mode_now = "advanced" if mode == "advanced" else "simple"
        self.stateChanged.emit()

    def _mode(self) -> str:
        return self._mode_now

    # ── The source ───────────────────────────────────────────────────
    def _suggest_out(self) -> str:
        src = self.src_row.path
        return self.suggest_output(src, "web", ".webm") if src else ""

    def _source_changed(self, path: str) -> None:
        """Read again on every change (browse, typing, paste, drag-and-drop, recent files)."""
        tasks.submit(
            partial(ff.try_probe, path),
            on_done=lambda info: self._read(path, info),
            name="WebMProbe",
        )

    def _read(self, path: str, info: ff.MediaInfo | None) -> None:
        if path != self.src_row.path:
            return
        src = self.loaded
        if info is None or not info.has_video:
            src.path, src.duration = "", 0.0
            self._info_text, self._info_bad = t("webm_maker.not_a_readable_video"), True
            self.stateChanged.emit()
            self.simple.update_estimate()
            return
        v = info.require_video()
        w, h = v.display_size
        src.path, src.width, src.height, src.duration = path, w, h, info.duration
        src.fps = round(v.fps or 0.0, 3)
        src.pixfmt = v.pix_fmt or ""
        src.has_audio = info.has_audio
        src.aspect = w / h if h else 1.0
        mins, secs = divmod(int(info.duration), 60)
        size_mb = os.path.getsize(path) / 1024 / 1024 if os.path.isfile(path) else 0
        self._info_text = t(
            "webm_maker.w_h_src_fps_g_fps_mins",
            w=w,
            h=h,
            src_fps=src.fps,
            mins=mins,
            secs=secs,
            size_mb=size_mb,
        )
        self._info_bad = False
        self.stateChanged.emit()
        self.res.set_size(w, h, sliders_to=True)
        self.extras.show_source_pixfmt(src.pixfmt)
        self.target.update_budget()
        self.simple.update_estimate()
        if not self.out_row.path:
            self.out_row.set(self._suggest_out())

    # ── The encode ───────────────────────────────────────────────────
    def _start_render(self) -> None:
        src = self.src_row.path
        if not src or not os.path.exists(src):
            dialogs.showwarning(t("common.warning"), t("webm_maker.load_a_source_file_first"))
            return
        if self.loaded.path != src or not self.loaded.duration:  # typed since it was read
            self._read(src, ff.try_probe(src))
        if not self.loaded.duration:
            dialogs.showwarning(t("common.warning"), t("webm_maker.load_a_source_file_first"))
            return
        try:
            job = self.simple.job(self._say) if self._mode() == "simple" else self._advanced_job()
        except ValueError as exc:
            dialogs.showerror(t("common.error"), str(exc))
            return
        out = self.confirm_output(
            self.out_row.path or self._suggest_out(), [src], default_ext=".webm"
        )
        if not out:
            return
        self.out_row.set(out)
        self._run_job(src, out, job)

    def _advanced(self) -> webm.Advanced:
        """The Advanced tab's choices as set."""
        codec = self.codec.codec.get()
        _, vp9_cpu, vp9_deadline, vp8_cpu, _crf = self.target.preset()
        return webm.Advanced(
            codec=codec,
            cpu_used=vp8_cpu if codec == "VP8" else vp9_cpu,
            deadline=vp9_deadline,
            two_pass=self.codec.two_pass.get(),
            tile_columns=self.extras.tile_cols.get(),
            row_mt=self.extras.row_mt.get(),
            pixfmt=self.extras.pixfmt.value.value,
            size=self.res.size(),
            fps=self.extras.fps.get(),
            audio_codec=self.sound.encoder(),
            audio_bitrate=self.sound.bitrate.get(),
            strip_metadata=self.extras.strip_meta.get(),
            loop=self.extras.loop.get(),
        )

    def _advanced_job(self) -> webm.WebmJob:
        size_limited = self.target.limit_on.get()
        start, until = self.trim.span()
        length = webm.trimmed(start, until, self.loaded.duration)
        webm.check_trim(start, length, self.loaded.duration)
        choices = self._advanced()
        audio_kbps = (
            int(choices.audio_bitrate.replace("k", "") or 128) if choices.audio_codec else 0
        )
        cap_bytes, bitrate, crf, size_mb = None, 0, 0, 0.0
        if size_limited:
            cap_bytes, bitrate, size_mb = webm.size_target(
                self.target.size_mb.get(), length, audio_kbps
            )
        else:
            crf = self.target.crf_value()
        job, warn = webm.advanced_job(
            choices,
            start,
            length,
            self.loaded.source(),
            crf=crf,
            bitrate=bitrate,
            cap_bytes=cap_bytes,
        )
        if warn:
            self._say(warn)
        self._say(
            f"Advanced · {choices.codec} · "
            + (f"{bitrate} kbps for {size_mb:g} MB" if size_limited else f"CRF {crf}")
            + f" · {length:.1f}s"
        )
        return job

    def _run_job(self, src: str, out: str, job: webm.WebmJob) -> None:
        self.status_var.set("Queued…")
        common.queue_job(
            self,
            common.Job(
                name="WebM Encode",
                out=out,
                work=webm.WebmEncode(src, job).run,
                duration=job.dur,
                inputs=[src],
            ),
            hooks=Hooks(on_complete=partial(self._job_done, out)),
        )

    def _job_done(self, out: str, _tid: str, rc: int) -> None:
        if rc == 0 and os.path.exists(out):
            mb = os.path.getsize(out) / 1024 / 1024
            self.status_var.set(f"✅  Done  →  {mb:.2f} MB  ({out})")
        elif rc == -1:
            self.status_var.set("Cancelled.")
        else:
            self.status_var.set("❌  Encode failed.")
