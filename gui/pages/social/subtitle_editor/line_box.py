"""gui/pages/social/subtitle_editor/line_box.py - the chosen line's start, end and
words, changed as they are typed (after a pause, or at once on Enter, leaving
the box, or :meth:`LineBox.flush`)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ui
from core.i18n import t
from core.subdoc import Cue
from gui.kit.time_fields import Moment, Source

TYPING_PAUSE = 500  # ms after the last key before a typed change is made


class LineBox(QObject):
    """Shows one line (:meth:`show`); *on_times()* / *on_text()* are told when its
    times or words were changed by typing - they read :attr:`row`, :meth:`times`
    and :meth:`text`."""

    page_part = True
    changed = Signal()
    wordsChanged = Signal()

    def __init__(
        self,
        *,
        source: Source,
        here: Callable[[], float | None],
        on_times: Callable[[], object],
        on_text: Callable[[], object],
    ) -> None:
        super().__init__()
        self.row: int | None = None
        self._on = {"times": on_times, "text": on_text}
        self._jobs: dict[str, str] = {}
        self._filling = False
        self._here = here
        self._words = ""
        self._problem = ""
        self._length = ""
        self.start = Moment(
            source=source,
            here=lambda: self._here_or("start"),
            on_change=lambda: self._typed("times"),
            tip=t("subtitle_editor.start_here_tip"),
        )
        self.end = Moment(
            source=source,
            here=lambda: self._here_or("end"),
            on_change=lambda: self._typed("times"),
            tip=t("subtitle_editor.end_here_tip"),
        )

    # what the QML shows ────────────────────────────────────────────────────
    def _g_start(self) -> QObject:
        return self.start

    def _g_end(self) -> QObject:
        return self.end

    def _g_words(self) -> str:
        return self._words

    def _g_problem(self) -> str:
        return self._problem

    def _g_length(self) -> str:
        return self._length

    def _g_enabled(self) -> bool:
        return self.row is not None

    startMoment = Property(QObject, _g_start, constant=True)  # type: ignore[assignment]
    endMoment = Property(QObject, _g_end, constant=True)  # type: ignore[assignment]
    words = Property(str, _g_words, notify=wordsChanged)  # type: ignore[assignment]
    problem = Property(str, _g_problem, notify=changed)  # type: ignore[assignment]
    length = Property(str, _g_length, notify=changed)  # type: ignore[assignment]
    enabled = Property(bool, _g_enabled, notify=changed)  # type: ignore[assignment]

    @Slot(str)
    def type_words(self, text: str) -> None:
        """The words box as the person has typed it."""
        if text == self._words:
            return
        self._words = text
        self._typed("text")

    # ── showing a line ───────────────────────────────────────────────
    def show(self, row: int | None, c: Cue | None) -> None:
        """Show line *row* (None: no line chosen); changes still waiting are made first."""
        self.flush()
        self.row = row if c is not None else None
        self._filling = True
        try:
            self.start.set(c.start / 1000 if c else None)
            self.end.set(c.end / 1000 if c else None)
            self._words = c.text if c is not None else ""
        finally:
            self._filling = False
        self.wordsChanged.emit()
        self._problem = ""
        self.show_length(c)

    def show_length(self, c: Cue | None) -> None:
        self._length = (
            t("subtitle_editor.length_s", seconds=f"{c.duration / 1000:.2f}") if c else ""
        )
        self.changed.emit()

    def say(self, problem: str) -> None:
        """Show why a typed change can't be made ("" when it can)."""
        self._problem = problem
        self.changed.emit()

    def _here_or(self, which: str) -> float:
        """The preview's moment for ◉ - or, with no video, the time as it is."""
        at = self._here()
        if at is not None:
            return at
        picker = self.start if which == "start" else self.end
        try:
            return picker.seconds(0.0) or 0.0
        except ValueError:
            return 0.0

    # ── what was typed ───────────────────────────────────────────────
    def times(self) -> tuple[int, int]:
        """(start, end) in ms - ValueError with a sentence when one isn't a time."""
        start = self.start.seconds(None, t("subtitle_editor.start"))
        end = self.end.seconds(None, t("subtitle_editor.end"))
        if start is None or end is None:
            raise ValueError(t("subtitle_editor.end_after_start"))
        return round(start * 1000), round(end * 1000)

    def text(self) -> str:
        return self._words

    def _typed(self, what: str) -> None:
        if self._filling or self.row is None:
            return
        job = self._jobs.pop(what, None)
        if job is not None:
            ui.after_cancel(job)
        self._jobs[what] = ui.after(TYPING_PAUSE, lambda: self._fire(what))

    def _fire(self, what: str) -> None:
        if self._jobs.pop(what, None) is not None:
            self._on[what]()

    @Slot()
    def flush(self) -> None:
        """Make the changes still waiting for a pause in the typing, now."""
        for what in list(self._jobs):
            ui.after_cancel(self._jobs.pop(what))
            self._on[what]()
