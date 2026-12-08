"""gui/kit/timeline.py - a part of a video, and a playhead in it (Tk's VideoTimeline).

``Wb.RangeBar { range: page.parts.timeline }`` draws it: the in and out handles,
the playhead, ticks; drag them, or press , and . to move the one used last by a
frame (Shift: a second), i and o to set in and out at the playhead.

    self.timeline = TimeRange(on_change=self._moved)   # on_change(start, end, playhead)
    self.timeline.set_duration(info.duration, info.fps)
    start, end = self.timeline.get_range()
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot


def snap(seconds: float, fps: float, frames: int = 0) -> float:
    """*seconds* moved to the nearest frame's start, then *frames* frames on."""
    fps = fps or 30.0
    return max(0.0, (round(seconds * fps) + frames) / fps)


def clock(seconds: float, *, tenths: bool = True) -> str:
    """1:02:03.4 / 2:03.4 (as the bar shows times)."""
    seconds = max(0.0, seconds)
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    body = f"{s:04.1f}" if tenths else f"{int(s):02d}"
    return f"{int(h)}:{int(m):02d}:{body}" if h >= 1 else f"{int(m)}:{body}"


class TimeRange(QObject):
    """A part (start..end) of a *duration*, and a playhead (see the module's docstring)."""

    page_part = True
    changed = Signal()
    seeked = Signal(float)  # the playhead was moved by the person

    def __init__(
        self,
        on_change: Callable[[float, float, float], object] | None = None,
        *,
        show_handles: bool = True,
    ) -> None:
        super().__init__()
        self._duration = 0.0
        self._start = 0.0
        self._end = 0.0
        self._playhead = 0.0
        self._last = "playhead"
        self.fps = 30.0
        self._on_change = on_change
        self._handles = show_handles

    # ── Python (as VideoTimeline) ────────────────────────────────────────────
    def set_duration(self, dur: float, fps: float | None = None) -> None:
        if fps:
            self.fps = fps
        self._duration = max(0.0, float(dur or 0.0))
        self._start, self._end = 0.0, self._duration
        self._playhead = 0.0
        self.changed.emit()

    def set_range(self, start: float, end: float) -> None:
        self._start = max(0.0, min(start, self._duration))
        self._end = max(self._start, min(end, self._duration))
        self.changed.emit()

    def get_range(self) -> tuple[float, float]:
        return self._start, self._end

    def get_playhead(self) -> float:
        return self._playhead

    def set_playhead(self, t: float) -> None:
        self._playhead = max(0.0, min(t, self._duration))
        self.changed.emit()

    @property
    def position(self) -> float:
        return self._playhead

    @property
    def duration(self) -> float:
        return self._duration

    def seek(self, seconds: float) -> None:
        self._last = "playhead"
        self.set_playhead(seconds)
        self._fire()

    @Slot()
    def mark_in(self) -> None:
        if self._handles and self._duration:
            self._start = min(self._playhead, max(0.0, self._end - 1.0 / (self.fps or 30)))
            self._last = "start"
            self.changed.emit()
            self._fire()

    @Slot()
    def mark_out(self) -> None:
        if self._handles and self._duration:
            self._end = max(self._playhead, self._start + 1.0 / (self.fps or 30))
            self._last = "end"
            self.changed.emit()
            self._fire()

    @Slot(int)
    def step_frames(self, n: int) -> None:
        """Move the handle used last (in, out, or the playhead) *n* frames."""
        if self._duration <= 0:
            return
        fps = self.fps or 30.0
        last = max(0.0, self._duration - 1.0 / fps)
        which = self._last if self._handles else "playhead"
        if which == "start":
            self._start = min(snap(self._start, fps, n), max(0.0, self._end - 1.0 / fps))
        elif which == "end":
            self._end = max(min(self._duration, snap(self._end, fps, n)), self._start + 1.0 / fps)
        else:
            self._playhead = min(last, snap(self._playhead, fps, n))
        self.changed.emit()
        self._fire()

    def _fire(self) -> None:
        if self._on_change is not None:
            self._on_change(self._start, self._end, self._playhead)

    # ── QML ──────────────────────────────────────────────────────────────────
    def _g_duration(self) -> float:
        return self._duration

    def _g_start(self) -> float:
        return self._start

    def _g_end(self) -> float:
        return self._end

    def _g_playhead(self) -> float:
        return self._playhead

    def _g_handles(self) -> bool:
        return self._handles

    def _g_fps(self) -> float:
        return self.fps

    length = Property(float, _g_duration, notify=changed)  # type: ignore[assignment]
    start = Property(float, _g_start, notify=changed)  # type: ignore[assignment]
    end = Property(float, _g_end, notify=changed)  # type: ignore[assignment]
    playhead = Property(float, _g_playhead, notify=changed)  # type: ignore[assignment]
    handles = Property(bool, _g_handles, constant=True)  # type: ignore[assignment]
    rate = Property(float, _g_fps, notify=changed)  # type: ignore[assignment]

    @Slot(str, float)
    def drag(self, which: str, seconds: float) -> None:
        """The person dragged *which* ("start", "end", "playhead") to *seconds*."""
        seconds = max(0.0, min(seconds, self._duration))
        gap = 1.0 / (self.fps or 30.0)
        if which == "start":
            self._start = min(seconds, max(0.0, self._end - gap))
        elif which == "end":
            self._end = max(seconds, self._start + gap)
        else:
            self._playhead = seconds
            self.seeked.emit(seconds)
        self._last = which
        self.changed.emit()
        self._fire()

    @Slot(float, result=str)
    def clock(self, seconds: float) -> str:
        return clock(seconds)
