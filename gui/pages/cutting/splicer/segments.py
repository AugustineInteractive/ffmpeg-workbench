"""The Splicer: one part of a source clip to splice in."""

from __future__ import annotations

import os

from PySide6.QtCore import Property, QObject, Signal

from core.i18n import t
from core.ops.splicer import segment_length
from gui.kit.time_fields import seconds_text
from gui.kit.var import BooleanVar, StringVar


class Segment(QObject):
    """A part of *path* (*dur* s long): its start and end as typed, and whether it's used."""

    changed = Signal()

    def __init__(self, path: str, dur: float, span: tuple[float, float]) -> None:
        super().__init__()
        self.path = path
        self.dur = dur
        self.start = StringVar(seconds_text(span[0]))
        self.end = StringVar(f"{span[1]:.3f}")
        self.include = BooleanVar(True)
        for var in (self.start, self.end, self.include):
            var.trace_add("write", lambda *_: self.changed.emit())

    @property
    def length(self) -> float | None:
        """Its length in seconds (None when the times can't be used)."""
        return segment_length(self.start.get(), self.end.get())

    def _g_name(self) -> str:
        return os.path.basename(self.path)

    def _g_length(self) -> str:
        length = self.length
        return t("splicer.invalid") if length is None else f"{length:.2f}s"

    def _g_start(self) -> QObject:
        return self.start

    def _g_end(self) -> QObject:
        return self.end

    def _g_include(self) -> QObject:
        return self.include

    name = Property(str, _g_name, constant=True)  # type: ignore[assignment]
    lengthText = Property(str, _g_length, notify=changed)  # type: ignore[assignment]
    startVar = Property(QObject, _g_start, constant=True)  # type: ignore[assignment]
    endVar = Property(QObject, _g_end, constant=True)  # type: ignore[assignment]
    includeVar = Property(QObject, _g_include, constant=True)  # type: ignore[assignment]
