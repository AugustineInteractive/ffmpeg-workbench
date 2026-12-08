"""gui/kit/compare.py - a video before and after the page's filter (Tk's CompareView).

``Wb.CompareView { compare: page.parts.compare }`` shows the two over each
other with a line to drag between them (or side by side); one position, one
Play for both.

    self.compare = Compare()
    self.compare.load(path)
    self.compare.set_filter(chain)        # the "after" side only
"""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ffmpeg as ff
from gui.kit.preview import Preview
from gui.kit.var import DoubleVar


class Compare(QObject):
    page_part = True
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.view_before = Preview()
        self.view_after = Preview()
        self.views = [self.view_before, self.view_after]
        self._duration = 0.0
        self._pos = DoubleVar(0.0)  # kept by 1.4 recipes as compare._pos
        self.view_after.on_play_end = self.changed.emit

    def _g_before(self) -> Preview:
        return self.view_before

    def _g_after(self) -> Preview:
        return self.view_after

    def _g_duration(self) -> float:
        return self._duration

    def _g_pos(self) -> float:
        return float(self._pos.get())

    def _g_playing(self) -> bool:
        return self.view_after.playing

    before = Property(QObject, _g_before, constant=True)  # type: ignore[assignment]
    after = Property(QObject, _g_after, constant=True)  # type: ignore[assignment]
    length = Property(float, _g_duration, notify=changed)  # type: ignore[assignment]
    at = Property(float, _g_pos, notify=changed)  # type: ignore[assignment]
    isPlaying = Property(bool, _g_playing, notify=changed)  # type: ignore[assignment]

    @property
    def playing(self) -> bool:
        return self.view_after.playing

    @property
    def position(self) -> float:
        return float(self._pos.get())

    def load(self, path: str | None, at: float | None = None) -> None:
        self.stop()
        info = ff.try_probe(path) if path else None
        self._duration = info.duration if info else 0.0
        self._pos.set(at if at is not None else self._duration * 0.25)
        for view in self.views:
            view.load(path, self._duration, self.position)
        self.changed.emit()

    def set_filter(self, vf: str, keep_time: bool = False) -> None:
        self.view_after.set_filter(vf, keep_time)

    @Slot(float)
    def seek(self, seconds: float) -> None:
        self._pos.set(max(0.0, min(seconds, self._duration)))
        for view in self.views:
            view.show(self.position)
        if self.playing:
            self.play()
        self.changed.emit()

    @Slot()
    def toggle_play(self) -> None:
        self.stop() if self.playing else self.play()

    def play(self) -> None:
        for view in self.views:
            view.play()
        self.changed.emit()

    def stop(self) -> None:
        was = self.playing
        for view in self.views:
            view.stop()
        if was and self.view_after.path:
            for view in self.views:
                view.show(self.position)
        self.changed.emit()
