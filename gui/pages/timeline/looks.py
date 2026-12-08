"""Timeline Editor: what a clip shows inside - small pictures from along a video
or a picture, a sound clip's waveform, and its fades - drawn on the graphics
card's side by one painted item per clip (``ClipFill``, only the part of the
clip on screen, so a long clip zoomed far in stays cheap).

The pictures and the peaks are read once per file, in the background
(core/timeline_media.py); ``arrived`` says when some came in."""

from __future__ import annotations

import contextlib
from typing import Any

from PySide6.QtCore import Property, QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtQml import qmlRegisterType
from PySide6.QtQuick import QQuickItem, QQuickPaintedItem

from core import tasks
from core import timeline as tl
from core import timeline_media as tm

MAX_TILES = 300  # pictures drawn in one clip, at most
MAX_POINTS = 1500  # waveform points in one clip, at most
THUMB_H = 40  # the pictures' height, in pixels


class Looks(QObject):
    """Waveforms and pictures for the clips (see the module's docstring)."""

    arrived = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.peaks: dict[str, list[float]] = {}
        self.pictures: dict[str, list[tuple[float, QImage]]] = {}
        self._asked: set[tuple[str, str]] = set()

    def peaks_of(self, path: str) -> list[float] | None:
        if path not in self.peaks and ("peaks", path) not in self._asked:
            self._asked.add(("peaks", path))
            tasks.submit(
                lambda: tm.peaks(path),
                on_done=lambda v: self._got_peaks(path, v),
                name="TimelineWaveform",
            )
        return self.peaks.get(path)

    def pictures_of(self, path: str, duration: float) -> list[tuple[float, QImage]]:
        if path not in self.pictures and ("pictures", path) not in self._asked:
            self._asked.add(("pictures", path))
            tasks.submit(
                lambda: tm.thumbnails(path, duration, THUMB_H * 2),
                on_done=lambda shots: self._got_pictures(path, shots),
                name="TimelinePictures",
            )
        return self.pictures.get(path, [])

    def _got_peaks(self, path: str, levels: list[float]) -> None:
        self.peaks[path] = levels
        self.arrived.emit()

    def _got_pictures(self, path: str, shots: list[tuple[float, bytes]]) -> None:
        images = [(t, QImage.fromData(png)) for t, png in shots]
        self.pictures[path] = [(t, im) for t, im in images if not im.isNull()]
        self.arrived.emit()


class ClipFill(QQuickPaintedItem):
    """``ClipFill { tracks: page.parts.canvas; clipId: ...; offset: ... }`` - the
    inside of one clip, from *offset* pixels after its start, as wide as the item."""

    changed = Signal()

    def __init__(self, parent: QQuickItem | None = None) -> None:
        super().__init__(parent)
        self._tracks: Any = None
        self._clip_id = ""
        self._offset = 0.0
        self._wave = QColor("#A8E6B8")
        self.setAntialiasing(True)

    # ── properties ───────────────────────────────────────────────────────────
    def _g_tracks(self) -> QObject | None:
        return self._tracks

    def _s_tracks(self, tracks: QObject | None) -> None:
        if tracks is self._tracks:
            return
        for old in self._sources():
            with contextlib.suppress(RuntimeError, TypeError):
                old.disconnect(self.update)
        self._tracks = tracks
        for src in self._sources():
            src.connect(self.update)
        self.changed.emit()
        self.update()

    def _sources(self) -> list[Any]:
        t = self._tracks
        return [t.redrawn, t.looks.arrived, t.zoomChanged] if t is not None else []

    def _g_clip(self) -> str:
        return self._clip_id

    def _s_clip(self, clip_id: str) -> None:
        self._clip_id = clip_id
        self.changed.emit()
        self.update()

    def _g_offset(self) -> float:
        return self._offset

    def _s_offset(self, offset: float) -> None:
        self._offset = offset
        self.changed.emit()
        self.update()

    def _g_wave(self) -> QColor:
        return self._wave

    def _s_wave(self, colour: QColor) -> None:
        self._wave = QColor(colour)
        self.update()

    tracks = Property(QObject, _g_tracks, _s_tracks, notify=changed)  # type: ignore[assignment]
    clipId = Property(str, _g_clip, _s_clip, notify=changed)  # type: ignore[assignment]
    offset = Property(float, _g_offset, _s_offset, notify=changed)  # type: ignore[assignment]
    waveColour = Property(QColor, _g_wave, _s_wave, notify=changed)  # type: ignore[assignment]

    # ── drawing ──────────────────────────────────────────────────────────────
    def paint(self, painter: QPainter) -> None:
        t = self._tracks
        clip = t.find(self._clip_id) if t is not None and self._clip_id else None
        if t is None or clip is None or self.width() < 2:
            return
        zoom = float(t.zoom)
        if clip.path and clip.kind in ("video", "image"):
            self._pictures(painter, clip, zoom)
        elif clip.path and clip.kind == "audio":
            self._waveform(painter, clip, zoom)
        self._fades(painter, clip, zoom)

    def _source_time(self, c: tl.Clip, x: float, zoom: float) -> float:
        """The source's time shown at *x* (pixels from the clip's start)."""
        return c.src_in + x / zoom * c.speed

    def _pictures(self, painter: QPainter, c: tl.Clip, zoom: float) -> None:
        duration = 0.0 if c.kind == "image" else c.src_duration
        shots = self._tracks.looks.pictures_of(c.path, duration)
        if not shots:
            return
        h = self.height()
        first = shots[0][1]
        tile = max(8.0, first.width() * h / max(1, first.height()))
        # tiles sit on a grid from the clip's start, so they don't slide while scrolling
        x = (self._offset // tile) * tile
        end = self._offset + self.width()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for _ in range(MAX_TILES):
            if x >= end:
                break
            at = self._source_time(c, x + tile / 2, zoom)
            image = min(shots, key=lambda s: abs(s[0] - at))[1]
            painter.drawImage(QRectF(x - self._offset, 0, tile, h), image)
            x += tile

    def _waveform(self, painter: QPainter, c: tl.Clip, zoom: float) -> None:
        levels = self._tracks.looks.peaks_of(c.path)
        if not levels:
            return
        h = self.height()
        mid, half = h / 2, h / 2 - 1
        rate = tm.PEAKS_PER_SECOND
        step = max(2.0, self.width() / MAX_POINTS)
        top: list[QPointF] = []
        bottom: list[QPointF] = []
        x = 0.0
        while x <= self.width():
            a = int(self._source_time(c, self._offset + x, zoom) * rate)
            b = max(a + 1, int(self._source_time(c, self._offset + x + step, zoom) * rate))
            peak = max(levels[a:b], default=0.0) * c.volume if a < len(levels) else 0.0
            level = min(1.0, peak) ** 0.5  # square root: quiet sound still shows
            top.append(QPointF(x, mid - level * half))
            bottom.append(QPointF(x, mid + level * half))
            x += step
        if len(top) < 2:
            return
        path = QPainterPath(top[0])
        for p in [*top[1:], *reversed(bottom)]:
            path.lineTo(p)
        path.closeSubpath()
        painter.fillPath(path, QBrush(self._wave))

    def _fades(self, painter: QPainter, c: tl.Clip, zoom: float) -> None:
        """The crossfade as a dark wedge; fades as lines from the corner."""
        h = self.height()
        x0 = -self._offset
        if c.crossfade > 0:
            w = c.crossfade * zoom
            wedge = QPainterPath(QPointF(x0, h))
            wedge.lineTo(QPointF(x0 + w, 0))
            wedge.lineTo(QPointF(x0 + w, h))
            wedge.closeSubpath()
            painter.fillPath(wedge, QBrush(QColor(0, 0, 0, 110)))
        pen = QPen(QColor(255, 255, 255, 200), 1.5)
        pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        if c.fade_in > 0:
            painter.drawLine(QPointF(x0, h), QPointF(x0 + c.fade_in * zoom, 0))
        if c.fade_out > 0:
            x1 = x0 + c.duration * zoom
            painter.drawLine(QPointF(x1 - c.fade_out * zoom, 0), QPointF(x1, h))


_registered: list[bool] = []


def register() -> None:
    """``import WbTimeline`` in the page's QML gives ``ClipFill`` (once)."""
    if not _registered:
        qmlRegisterType(ClipFill, "WbTimeline", 1, 0, "ClipFill")  # pyright: ignore[reportCallIssue, reportArgumentType]
        _registered.append(True)
