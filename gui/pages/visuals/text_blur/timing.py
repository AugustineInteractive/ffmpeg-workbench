"""Text Blurrer: how much longer than it was found each box stays hidden."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject

from core.ops import text_find as tf
from gui.kit.var import DoubleVar


class TimeMargin(QObject):
    """The "Time margin" slider: every chosen box is hidden this many seconds
    before it was found and after it went, so text that fades in and out is
    never readable for a moment.  *duration()* is the video's length;
    *refresh()* after any change."""

    page_part = True

    def __init__(self, duration: Callable[[], float], refresh: Callable[[], object]) -> None:
        super().__init__()
        self._duration = duration
        self.var = DoubleVar(0.0)
        self.var.trace_add("write", lambda *_: refresh())

    def widen(self, found: tf.Found) -> tf.Found:
        """*found* hidden for the margin's seconds longer at each end."""
        return found.lengthened(float(self.var.get()), self._duration())
