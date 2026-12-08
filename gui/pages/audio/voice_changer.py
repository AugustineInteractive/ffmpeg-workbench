"""gui/pages/audio/voice_changer.py - Voice Changer

Chipmunk, deep/anonymous, robot, radio, stadium echo and more - or any pitch in
semitones.  Pitch changes keep the speed (and optionally the voice's formants)
using Rubber Band when available, with the source's real sample rate otherwise.
Works on audio files and on videos (picture kept), on the whole sound or only
between two times (core/ops/audio_span.py).
"""

from __future__ import annotations

from PySide6.QtCore import Property, Slot

from core import ffmpeg as ff
from core.i18n import Labels, t
from core.ops import audio_span
from core.ops import voice as vc
from core.ops.shared import audio_filter_cmd
from core.tools import ToolId
from gui.kit import common, dialogs, listen
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.time_fields import Span
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.kit.widgets import pick_other

#: how vc.PRESETS is shown (in the current language)
PRESET_LABELS = Labels("voice_changer.presets", {k: v.label for k, v in vc.PRESETS.items()})


class VoiceChangerPage(Page):
    TOOL = ToolId.VOICE_CHANGER

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self.src_row = FileBox(self.src_var, kind="media", on_change=self._source_changed)
        self.preset_var = StringVar(PRESET_LABELS["chipmunk"])
        self.semi_var = DoubleVar(4)
        self.formant_var = BooleanVar(False)
        self.span_on = BooleanVar(False)
        self.span = Span(start="0", end="", end_hint=t("voice_changer.span_hint"))
        self.out_row = SaveBox(
            kind="media", suggest=lambda: self.suggest_output(self.src_row.path, "voice")
        )
        self.main_action = self._render

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)

    def _g_presets(self) -> list[str]:
        return list(PRESET_LABELS.values())

    presetChoices = Property("QVariantList", _g_presets, constant=True)  # type: ignore[assignment]

    @Slot()
    def surprise(self) -> None:
        """🎲 Surprise me: another voice, at random."""
        self.preset_var.set(pick_other(list(PRESET_LABELS.values()), self.preset_var.get()))

    def _span(self, info: ff.MediaInfo | None) -> tuple[float, float | None] | None:
        """The part to change (None: all of it).  ValueError when the times can't be used."""
        if not self.span_on.get():
            return None
        return self.span.span(info.duration if info else None)

    def chain(self, info: ff.MediaInfo | None, offset: float = 0.0) -> str:
        """The -af for the chosen voice (between the chosen times, moved *offset*
        seconds earlier for a preview that starts there).  ValueError for bad times."""
        key = PRESET_LABELS.code_of(self.preset_var.get(), "chipmunk")
        sr = info.require_audio().sample_rate if info is not None and info.audio else 48000
        af = vc.voice_filter(
            key, float(self.semi_var.get()), sr, self.formant_var.get(), vc.rubberband_available()
        )
        span = self._span(info)
        if span is None:
            return af
        start, end = audio_span.shifted(*span, offset)
        return audio_span.only_between(af, start, end, rate=sr or 48000, tag="vc")

    def _chain_or_say(self, info: ff.MediaInfo | None, offset: float = 0.0) -> str | None:
        """chain(), or None after saying why the times can't be used."""
        try:
            return self.chain(info, offset)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return None

    @Slot()
    def preview(self) -> None:
        src = self.src_row.path
        info = ff.try_probe(src) if src else None
        start = min(5.0, (info.duration / 3) if info else 0)
        if self.span_on.get():  # from just before the part that changes
            try:
                span = self._span(info)
            except ValueError:
                span = None
            start = max(0.0, span[0] - 1.0) if span else start
        af = self._chain_or_say(info, start)
        if af is not None:
            listen.preview_audio(src, af, start=start)

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src, need_video=False)
        if info is None:
            return
        if not info.has_audio:
            dialogs.showwarning(t("common.warning"), t("voice_changer.this_file_has_no_audio"))
            return
        out = common.output_for(self, self.out_row, src, "voice")
        if not out:
            return
        af = self._chain_or_say(info)
        if af is None:
            return
        cmd = audio_filter_cmd(src, af, out, info)
        self.log_line(t("voice_changer.effect_preset_var", preset_var=self.preset_var.get()))
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=info.duration or None,
            output=out,
            inputs=[src],
            name="Voice Changer",
        )
