"""gui/pages/audio/muter.py - The Muter

Silence (or bleep) chosen moments - swearing, names, background music - with
short fades so cuts don't click, turn them down to a level (keeping some of the
sound), or mute / remove the whole track.  The muting is sample-accurate: one
gain envelope built from the moments.  The picture is copied untouched.
"""

from __future__ import annotations

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core.i18n import Labels, t
from core.ops import mute
from core.ops.shared import audio_filter_cmd, strip_audio_cmd
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.time_fields import Span
from gui.kit.var import DoubleVar, StringVar

MODES = Labels(
    "muter.modes",
    {
        "silence": "Silence the chosen moments",
        "bleep": "Bleep the chosen moments (1 kHz tone)",
        "silent_track": "Replace all sound with silence (keeps a silent track)",
        "remove": "Remove the audio track completely",
    },
)


def modes() -> dict[str, str]:
    """Every mode by its code, as shown (in the current language)."""
    shown = dict(MODES.items())
    return {
        "silence": shown["silence"],
        "bleep": shown["bleep"],
        "lower": t("muter.modes.lower"),
        "silent_track": shown["silent_track"],
        "remove": shown["remove"],
    }


class MuterPage(Page):
    TOOL = ToolId.MUTER
    momentsChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self.ranges: list[tuple[float, float]] = []
        self._info: ff.MediaInfo | None = None
        self.src_row = FileBox(self.src_var, kind="media", on_change=self._source_changed)
        self.preview = Preview(384, 216)
        self.pos_var = DoubleVar(0)
        self.pos_var.trace_add("write", lambda *_: self.preview.show(float(self.pos_var.get())))
        self.span = Span(start="", here=lambda: float(self.pos_var.get()))
        self.mode_var = StringVar("silence")
        self.fade_var = StringVar("0.05")
        self.level_var = StringVar("20")
        self.out_row = SaveBox(
            kind="media", suggest=lambda: self.suggest_output(self.src_row.path, "muted")
        )
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_modes(self) -> list[dict[str, str]]:
        return [{"value": k, "text": v} for k, v in modes().items()]

    def _g_moments(self) -> list[str]:
        return [
            f"{ff.format_time(x)}  →  {ff.format_time(y)}   ({y - x:.2f}s)" for x, y in self.ranges
        ]

    def _g_spans(self) -> list[dict[str, float]]:
        return [{"start": x, "end": y} for x, y in self.ranges]

    modeChoices = Property("QVariantList", _g_modes, constant=True)  # type: ignore[assignment]
    moments = Property("QVariantList", _g_moments, notify=momentsChanged)  # type: ignore[assignment]
    spans = Property("QVariantList", _g_spans, notify=momentsChanged)  # type: ignore[assignment]

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        dur = self._info.duration if self._info else 0.0
        self.preview.load(path, dur, 0.0)
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "muted"))

    def add_range(self, a: float, b: float) -> None:
        if b <= a:
            raise ValueError("The end must be after the start.")
        self.ranges.append((a, b))
        self.ranges.sort()
        self.momentsChanged.emit()

    # i / o (and the buttons): the moment starts / ends at the frame shown
    def mark_in(self) -> None:
        self.span.start.use_here()

    def mark_out(self) -> None:
        self.span.end.use_here()

    @Slot()
    def add(self) -> None:
        try:
            start, end = self.span.span()
            if end is None:
                raise ValueError("Say where the muted part ends.")
            self.add_range(start, end)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))

    @Slot(int)
    def removeAt(self, index: int) -> None:
        if 0 <= index < len(self.ranges):
            del self.ranges[index]
            self.momentsChanged.emit()

    @Slot(int)
    def showAt(self, index: int) -> None:
        if 0 <= index < len(self.ranges):
            self.pos_var.set(self.ranges[index][0])

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src, need_video=False)
        if info is None:
            return
        mode = self.mode_var.get()
        if mode in ("silence", "bleep", "lower") and not self.ranges:
            dialogs.showwarning(t("common.warning"), t("muter.add_at_least_one_moment_to_mute"))
            return
        try:
            fade = common.number(self.fade_var.get() or "0", t("muter.fade"), 0, 5)
            level = (
                common.number(self.level_var.get() or "0", t("muter.level"), 0, 100) / 100
                if mode == "lower"
                else 0.0
            )
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = common.output_for(self, self.out_row, src, "muted")
        if not out:
            return
        if mode == "remove":
            cmd = strip_audio_cmd(src, out)
        elif mode == "silent_track":
            cmd = audio_filter_cmd(src, mute.SILENCE, out, info)
        else:
            af = mute.mute_filter(self.ranges, fade, mode == "bleep", level)
            cmd = audio_filter_cmd(src, af, out, info)
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=info.duration or None,
            output=out,
            inputs=[src],
            name="Muter",
        )
