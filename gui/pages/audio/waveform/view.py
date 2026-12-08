"""Waveform Editor: the waveform's state - the peaks, the part in view, the In
and Out marks, the regions - and what the mouse does to it.  The QML draws it
(WaveCanvas.qml) from :meth:`WaveView.columns` and :attr:`WaveView.regionSpans`.

Drag to select (In and Out), click for In, Shift+click for Out; the wheel
zooms around the pointer, Shift+wheel scrolls."""

from __future__ import annotations

import math
from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot

from core.ops import waveform as wf
from core.timecode import Timecode


def fmt(seconds: float) -> str:
    return f"{Timecode.of(seconds):.2}"


class WaveView(QObject):
    page_part = True
    changed = Signal()  # anything drawn changed
    marked = Signal()  # the marks moved (by the mouse)

    def __init__(self, regions: list[wf.Region], on_marked: Callable[[], object]) -> None:
        super().__init__()
        self._regions = regions
        self.peaks: list[float] = []  # linear 0..1, one per slice
        self.duration = 0.0
        self.span = (0.0, 0.0)  # visible time range
        self.mark_in = 0.0
        self.mark_out = 0.0
        self.playhead = -1.0  # where the selection being heard is (-1: not playing)
        self._from: float | None = None
        self._prev_out = 0.0
        self._message = ""
        self.marked.connect(on_marked)

    def set_message(self, text: str) -> None:
        self._message = text
        self.changed.emit()

    def redraw(self) -> None:
        self.changed.emit()

    # ── drawing ─────────────────────────────────────────────────────────────
    @Slot(int, result="QVariantList")
    def columns(self, width: int) -> list[float]:
        """The loudest peak under each of *width* columns (0..1)."""
        if not self.peaks or self.duration <= 0 or width < 2:
            return []
        a, b = self.span
        n = len(self.peaks)
        per = self.duration / n
        out: list[float] = []
        for x in range(width):
            t0, t1 = a + (b - a) * x / width, a + (b - a) * (x + 1) / width
            i0 = int(t0 / per)
            i1 = max(i0 + 1, math.ceil(t1 / per))
            chunk = self.peaks[max(0, i0) : min(n, i1)]
            out.append(max(chunk) if chunk else 0.0)
        return out

    @Slot(float, int, result=float)
    def xOf(self, seconds: float, width: int) -> float:
        a, b = self.span
        return (seconds - a) / max(b - a, 1e-6) * width

    def _sec(self, x: float, width: float) -> float:
        a, b = self.span
        return max(0.0, min(self.duration, a + (x / max(1.0, width)) * (b - a)))

    @Slot(int, result="QVariantList")
    def ruler(self, width: int) -> list[dict[str, object]]:
        """Ticks across the part in view (up to ten, ~90 px apart): their x and time."""
        a, b = self.span
        n = max(2, min(10, width // 90))
        return [{"x": i * width / n, "text": fmt(a + (b - a) * i / n)} for i in range(n + 1)]

    def _g_regions(self) -> list[dict[str, object]]:
        return [{"start": s, "end": e, "action": act} for s, e, act, _db in self._regions]

    def _g_in(self) -> float:
        return self.mark_in

    def _g_out(self) -> float:
        return self.mark_out

    def _g_ready(self) -> bool:
        return bool(self.peaks) and self.duration > 0

    def _g_message(self) -> str:
        return self._message

    def _g_head(self) -> float:
        return self.playhead

    regionSpans = Property("QVariantList", _g_regions, notify=changed)  # type: ignore[assignment]
    markIn = Property(float, _g_in, notify=changed)  # type: ignore[assignment]
    markOut = Property(float, _g_out, notify=changed)  # type: ignore[assignment]
    ready = Property(bool, _g_ready, notify=changed)  # type: ignore[assignment]
    message = Property(str, _g_message, notify=changed)  # type: ignore[assignment]
    head = Property(float, _g_head, notify=changed)  # type: ignore[assignment]

    # ── the mouse ───────────────────────────────────────────────────────────
    @Slot(float, float)
    def press(self, x: float, width: float) -> None:
        if self.duration <= 0:
            return
        self._from = self._sec(x, width)
        self._prev_out = self.mark_out

    @Slot(float, float)
    def drag(self, x: float, width: float) -> None:
        if self._from is None:
            return
        cur = self._sec(x, width)
        self.mark_in, self.mark_out = min(self._from, cur), max(self._from, cur)
        self.marked.emit()

    @Slot(float, float)
    def release(self, x: float, width: float) -> None:
        if self._from is None:
            return
        if abs(self._sec(x, width) - self._from) < 1e-3:  # a plain click moves In only
            self.mark_in = self._from
            self.mark_out = self._prev_out if self._prev_out > self.mark_in else self.duration
            self.marked.emit()
        self._from = None

    @Slot(float, float)
    def shiftClick(self, x: float, width: float) -> None:
        if self.duration > 0:
            self.mark_out = self._sec(x, width)
            if self.mark_out < self.mark_in:
                self.mark_in, self.mark_out = self.mark_out, self.mark_in
            self.marked.emit()

    @Slot(float, float, int, bool)
    def wheel(self, x: float, width: float, direction: int, scroll: bool) -> None:
        """Zoom in (*direction* > 0) or out around *x*; with *scroll*, move along."""
        if self.duration <= 0:
            return
        a, b = self.span
        span = b - a
        if scroll:
            shift = -direction * span * 0.15
            a, b = a + shift, b + shift
        else:
            pivot = self._sec(x, width)
            min_span = max(0.05, self.duration / max(1, len(self.peaks)) * 20)
            new = max(min_span, min(self.duration, span * (0.8 if direction > 0 else 1.25)))
            frac = (pivot - a) / span if span else 0.5
            a = pivot - frac * new
            b = a + new
        if a < 0:
            a, b = 0.0, b - a
        if b > self.duration:
            a, b = max(0.0, a - (b - self.duration)), self.duration
        self.span = (a, b)
        self.changed.emit()

    @Slot()
    def zoomSel(self) -> None:
        if self.mark_out - self.mark_in > 0.05:
            pad = (self.mark_out - self.mark_in) * 0.1
            self.span = (max(0.0, self.mark_in - pad), min(self.duration, self.mark_out + pad))
            self.changed.emit()

    @Slot()
    def zoomAll(self) -> None:
        self.span = (0.0, self.duration)
        self.changed.emit()
