"""gui/pages/audio/laugh_track/page.py - Laugh Track Remover

Canned laughter out of a programme: FFmpeg's filters stacked (a noise profile
learnt from the laughs, the centre channel, an EQ dip, a gate), or AI stem
separation when the separator program is installed.
"""

from __future__ import annotations

import os
from typing import ClassVar

from PySide6.QtCore import Slot

from core import ffmpeg as ff
from core import proc as _proc
from core.i18n import t
from core.ops import laugh_track as lt
from core.queue_manager import TaskContext
from core.separator import find_separator
from core.timecode import Timecode
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.note import Note
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import StringVar
from gui.pages.audio.laugh_track.engines import AiEngine, ClassicCleanup


class LaughTrackPage(Page):
    TOOL = ToolId.LAUGH_TRACK_REMOVER
    #: the names 1.4's recipes saved these settings under
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "_ai.model": "_ai_model",
        "_classic.profile.use": "_use_profile",
        "_classic.sample_start": "_sample_start",
        "_classic.sample_end": "_sample_end",
        "_classic.reduction": "_nr_strength",
        "_classic.noise_floor": "_noise_floor",
        "_classic.centre.use": "_use_center",
        "_classic.centre_mix": "_center_mix",
        "_classic.centre_only": "_stereo_cancel",
        "_classic.eq.use": "_use_eq",
        "_classic.eq_low": "_eq_low",
        "_classic.eq_high": "_eq_high",
        "_classic.eq_depth": "_eq_depth",
        "_classic.gate.use": "_use_gate",
        "_classic.gate_threshold": "_gate_thresh",
        "_classic.gate_ratio": "_gate_ratio",
    }

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.file_path = ""
        self.duration = 0.0
        self._channels = 2
        self._rate = 48000
        self._src_var = StringVar()
        self.src_row = FileBox(self._src_var, kind="media", on_change=self._load)
        self.source_note = Note()
        self._engine_var = StringVar("ffmpeg")
        self._ai = AiEngine()
        self._classic = ClassicCleanup()
        self._out_var = StringVar()
        self._export_mode = StringVar("video")
        self.out_row = SaveBox(self._out_var, kind="media", ext=".mp4")
        self._ai.check()
        self.main_action = self._render

    def _out_ext(self) -> str:
        return ".mp4" if self._export_mode.get() == "video" else ".wav"

    # ── the source ──────────────────────────────────────────────────────────
    def on_source_loaded(self, path: str) -> None:
        """Drag and drop / File > Open land here."""
        self._load(path)

    def _load(self, p: str) -> None:
        info = ff.try_probe(p)
        self.file_path = p
        if self._src_var.get() != p:
            self._src_var.set(p)
        audio = info.audio if info is not None else None
        self.duration = info.duration if info else 0.0
        self._channels = audio.channels if audio is not None else 2
        self._rate = (audio.sample_rate if audio is not None else 0) or 48000
        layout = audio.channel_layout if audio is not None else ""
        self.source_note.set(
            f"{Timecode.of(self.duration):.2}   {layout or str(self._channels) + ' ch'}"
        )

    # ── rendering ───────────────────────────────────────────────────────────
    def _build_af(self) -> str | None:
        """The combined filter for the FFmpeg engine (None: nothing ticked, or a
        setting that isn't a number - said in a message)."""
        try:
            return lt.filter_chain(self._classic.cleanup(self._channels, self._rate, self.duration))
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return None

    @Slot()
    def preview(self) -> None:
        if not self.file_path or self._engine_var.get() == "ai":
            return
        af = self._build_af()
        if not af:
            return
        self.stop_preview()
        self.preview_proc = _proc.spawn(
            lt.preview_cmd(self.file_path, af, t("laugh_track.ffmpeg_preview"))
        )

    def _render(self) -> None:
        typed = self._src_var.get().strip()
        if typed and os.path.isfile(typed) and typed != self.file_path:
            self._load(typed)
        if not self.file_path or not os.path.isfile(self.file_path):
            dialogs.showwarning(t("waveform.no_file_title"), t("common.no_input"))
            return
        ext = self._out_ext()
        out = self._out_var.get().strip() or self.suggest_output(self.file_path, "no_laughs", ext)
        out = self.confirm_output(out, [self.file_path], default_ext=ext)
        if not out:
            return
        self._out_var.set(out)
        if self._engine_var.get() == "ffmpeg":
            self._render_ffmpeg(out)
            return

        def ai_job(_progress: object, _cancel: object, ctx: TaskContext) -> int:
            return self._render_ai(out, ctx)

        common.queue_job(
            self,
            common.Job(name="Laugh Track (AI)", out=out, work=ai_job, inputs=[self.file_path]),
        )

    def _render_ffmpeg(self, out: str) -> None:
        af = self._build_af()
        if not af:
            return
        cmd = lt.render_cmd(self.file_path, af, out, video=self._export_mode.get() == "video")
        self.log_line(t("laugh_track.running_ffmpeg_engine_with_filters_af", af=af))
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=self.duration or None,
            output=out,
            inputs=[self.file_path],
            name="Laugh Track",
        )

    def _render_ai(self, out: str, ctx: TaskContext) -> int:
        """AI stem separation (audio-separator) inside a private job folder."""
        ai_cli = find_separator()
        if not ai_cli:
            raise RuntimeError(
                "The audio-separator program was not found - see the install notes above."
            )
        job = lt.AiSeparation(
            src=self.file_path,
            cli=ai_cli,
            model=self._ai.model.get().strip(),
            video=self._export_mode.get() == "video",
            duration=self.duration or None,
        )
        return job.run(ctx, out)
