"""gui/pages/social/youtube/time_range.py - the "Time range" box: download only a
section, picked by its times or from the video's chapters."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core.i18n import t
from gui.kit.time_fields import Span
from gui.kit.var import BooleanVar
from gui.pages.social.youtube.shared import fmt_dur


class TimeRange(QObject):
    """Trim on/off with its start and end, and the chapter list beside them."""

    page_part = True
    chaptersChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.trim = BooleanVar(False)
        self.section = Span(start="00:00:00", end="00:00:00", joiner=t("youtube.to"))
        self.chapters: list[dict[str, Any]] = []

    def _g_rows(self) -> list[str]:
        return [
            f"{fmt_dur(ch.get('start_time', 0))}  {ch.get('title', '')}" for ch in self.chapters
        ]

    def _g_trim(self) -> QObject:
        return self.trim

    def _g_section(self) -> QObject:
        return self.section

    chapterRows = Property("QVariantList", _g_rows, notify=chaptersChanged)  # type: ignore[assignment]
    trimVar = Property(QObject, _g_trim, constant=True)  # type: ignore[assignment]
    span_part = Property(QObject, _g_section, constant=True)  # type: ignore[assignment]

    def show_chapters(self, chapters: list[dict[str, Any]]) -> None:
        self.chapters = chapters
        self.chaptersChanged.emit()

    def set_length(self, seconds: float) -> None:
        """A newly read video ends the range at its end."""
        self.section.end.var.set(fmt_dur(seconds))

    @Slot(int)
    def pick_chapter(self, idx: int) -> None:
        """A chapter clicked: the section is that chapter."""
        if 0 <= idx < len(self.chapters):
            chap = self.chapters[idx]
            self.trim.set(True)
            self.section.start.var.set(fmt_dur(chap.get("start_time", 0)))
            self.section.end.var.set(fmt_dur(chap.get("end_time", 0)))

    def span(self) -> tuple[float, float] | None:
        """The section to download, None for the whole video.  ValueError (its
        message for the person) when a time can't be read or the end is missing."""
        if not self.trim.get():
            return None
        start, end = self.section.span()
        if end is None:
            raise ValueError(t("youtube.say_where_the_section_ends"))
        return start, end
