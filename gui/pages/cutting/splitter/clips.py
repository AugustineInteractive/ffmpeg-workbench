"""Manual Multi-Splitter: one clip of the list (its times and file-name suffix),
and the bar that fills the whole list in one go."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import Property, QObject, Signal
from PySide6.QtGui import QGuiApplication

from core import ffmpeg as ff
from core.i18n import t, t_or
from core.ops.splitter import (
    MAX_CLIPS,
    Cue,
    chapter_clips,
    cue_clips,
    cue_marks,
    equal_parts,
    every,
)
from core.timecode import Timecode
from gui.kit import common, dialogs
from gui.kit.var import StringVar

#: what a row nobody has edited yet holds before a video is loaded
UNSET = ("00:00:00", "00:00:10")


def ts(seconds: float) -> str:
    """HH:MM:SS.mmm - exact enough for any frame."""
    return f"{Timecode.of(seconds):H.3}"


class SplitClip(QObject):
    """One clip to cut out: its times and its file-name suffix."""

    changed = Signal()

    def __init__(self, number: int, start: str, end: str) -> None:
        super().__init__()
        self._number = number
        self.start = StringVar(start)
        self.end = StringVar(end)
        self.suffix = StringVar(f"_clip{number}")

    @property
    def number(self) -> int:
        return self._number

    @number.setter
    def number(self, value: int) -> None:
        self._number = value
        self.changed.emit()

    def seconds(self) -> tuple[float, float] | None:
        """(start, end) when both read as times."""
        try:
            return ff.parse_time(self.start.get()), ff.parse_time(self.end.get())
        except ValueError:
            return None

    def _g_title(self) -> str:
        return t("splitter.clip_i", i=self._number).rstrip(":：")

    def _g_start(self) -> QObject:
        return self.start

    def _g_end(self) -> QObject:
        return self.end

    def _g_suffix(self) -> QObject:
        return self.suffix

    title = Property(str, _g_title, notify=changed)  # type: ignore[assignment]
    startVar = Property(QObject, _g_start, constant=True)  # type: ignore[assignment]
    endVar = Property(QObject, _g_end, constant=True)  # type: ignore[assignment]
    suffixVar = Property(QObject, _g_suffix, constant=True)  # type: ignore[assignment]


Fill = Callable[[Sequence[tuple[float, float]], Sequence[str]], object]


class FillBar:
    """Fill the list in one go: equal parts, a part every N seconds, a clip per
    chapter of the video, or a clip per time in a list copied to the clipboard.
    *fill(ranges, names)* replaces the list."""

    def __init__(
        self, *, duration: Callable[[], float], source: Callable[[], str], fill: Fill
    ) -> None:
        self._duration, self._source, self._fill = duration, source, fill
        self.parts_var = StringVar("4")
        self.every_var = StringVar("60")

    @staticmethod
    def _warn(text: str) -> None:
        dialogs.showwarning(t("common.warning"), text)

    def fill_equal(self) -> None:
        try:
            parts = int(
                common.number(self.parts_var.get(), t_or("splitter.parts", "Parts"), 1, MAX_CLIPS)
            )
        except ValueError as exc:
            self._warn(str(exc))
            return
        self._fill(equal_parts(self._duration(), parts), ())

    def fill_every(self) -> None:
        try:
            seconds = common.number(
                self.every_var.get(), t_or("splitter.seconds", "Seconds"), 0.1, 1e6
            )
            ranges = every(self._duration(), seconds)
        except ValueError as exc:
            self._warn(str(exc))
            return
        self._fill(ranges, ())

    def _fill_cues(self, cues: Sequence[Cue]) -> None:
        if len(cues) > MAX_CLIPS:
            self._warn(t("splitter.too_many_cues", n=len(cues), max=MAX_CLIPS))
            return
        self._fill([(a, b) for a, b, _title in cues], [title for _a, _b, title in cues])

    def fill_chapters(self) -> None:
        """A clip per chapter, named after it."""
        info = ff.try_probe(self._source()) if self._source() else None
        if info is None:
            self._warn(t("common.no_input"))
            return
        cues = chapter_clips(info.chapters, self._duration())
        if not cues:
            self._warn(t("splitter.no_chapters"))
            return
        self._fill_cues(cues)

    def fill_clipboard(self, text: str | None = None) -> None:
        """A clip from each time in a list on the clipboard ("0:00 Intro") to the next."""
        if text is None:
            text = QGuiApplication.clipboard().text()
        cues = cue_clips(cue_marks(text), self._duration())
        if not cues:
            self._warn(t("splitter.no_times_on_clipboard"))
            return
        self._fill_cues(cues)
