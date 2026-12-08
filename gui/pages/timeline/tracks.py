"""Timeline Editor: the tracks and their clips (Tk's TimelineCanvas), as QML
draws them (TrackView.qml).

The QML lays the clips out from :class:`ClipModel` (one row per clip: its
track's row, where it starts, how long it is...) at ``zoom`` pixels a second,
and hands the mouse here in those pixels: press a clip to choose it, drag it to
move it - to another track of the same kind too - or one of its ends to trim
it; edges snap to the playhead and to other clips (``snapAt`` says where, for a
guide line).  Press the ruler (or empty track) to move the playhead.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Signal,
    Slot,
)

from core import timeline as tl
from core.ops.fxlab_labels import NAMES as EFFECT_NAMES
from gui.pages.timeline.looks import Looks

EDGE = 7  # pixels at a clip's ends that trim instead of move
SNAP = 9  # pixels within which an edge snaps
MIN_ZOOM, MAX_ZOOM = 4.0, 800.0
#: which track kinds a clip of each kind may go on
FITS = {
    "video": ("main", "overlay"),
    "image": ("main", "overlay"),
    "audio": ("audio",),
    "text": ("text",),
}
ROLES = (
    "clipId",
    "row",
    "start",
    "length",
    "kind",
    "label",
    "selected",
    "fadeIn",
    "fadeOut",
    "crossfade",
)


def effect_name(effect: str) -> str:
    """An effect's name as shown (its id when it is unknown)."""
    return EFFECT_NAMES.get(effect, effect)


def clip_label(c: tl.Clip) -> str:
    """A clip's name on the track: what it is, its effect and its speed."""
    return (
        tl.describe(c)
        + (f"  ✨{effect_name(c.effect)}" if c.effect else "")
        + (f"  {c.speed:g}×" if abs(c.speed - 1) > 1e-3 else "")
    )


class ClipModel(QAbstractListModel):
    """Every clip of the project, one row each (see the module's docstring).
    A refresh that keeps the same clips only tells the QML what changed, so a
    clip being dragged keeps its item."""

    def __init__(self) -> None:
        super().__init__()
        self._rows: list[dict[str, Any]] = []

    def roleNames(self) -> dict[int, QByteArray]:
        return {256 + i: QByteArray(name.encode()) for i, name in enumerate(ROLES)}

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex | None = None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self._rows)

    def data(self, index: QModelIndex | QPersistentModelIndex, role: int = 0) -> Any:
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        i = role - 256
        return self._rows[index.row()].get(ROLES[i]) if 0 <= i < len(ROLES) else None

    def show(self, project: tl.Project, selected: str | None) -> None:
        rows = [
            {
                "clipId": c.id,
                "row": r,
                "start": c.start,
                "length": c.duration,
                "kind": c.kind,
                "label": clip_label(c),
                "selected": c.id == selected,
                "fadeIn": c.fade_in,
                "fadeOut": c.fade_out,
                "crossfade": c.crossfade,
            }
            for r, track in enumerate(project.tracks)
            for c in track.clips
        ]
        if [r["clipId"] for r in rows] == [r["clipId"] for r in self._rows]:
            if rows != self._rows:
                self._rows = rows
                self.dataChanged.emit(self.index(0), self.index(len(rows) - 1))
            return
        self.beginResetModel()
        self._rows = rows
        self.endResetModel()


@dataclass
class _Drag:
    clip_id: str
    mode: str  # "move", "left", "right"
    x0: float
    start: float
    length: float
    src_in: float


class Tracks(QObject):
    """The project's tracks.  *changed(what)* is called after each edit ("edit")
    and when the playhead or the selection moves ("playhead", "select");
    *before_edit()* just before an edit starts (the page keeps an undo step)."""

    page_part = True
    redrawn = Signal()
    playheadMoved = Signal()
    zoomChanged = Signal()
    rowsChanged = Signal()

    def __init__(
        self,
        project: tl.Project,
        *,
        changed: Callable[[str], object],
        before_edit: Callable[[], object],
    ) -> None:
        super().__init__()
        self.project = project
        self._changed = changed
        self._before_edit = before_edit
        self.zoom = 60.0  # pixels per second
        self.playhead = 0.0
        self.selected: str | None = None
        self.view_width = 0.0  # the tracks' visible width, from the QML
        self._drag: _Drag | None = None
        self._snapped = -1.0
        self._rows: list[dict[str, Any]] = []
        self.clips = ClipModel()
        self.looks = Looks()
        self.redraw()

    # ── Python (as TimelineCanvas) ───────────────────────────────────────────
    def redraw(self) -> None:
        """Show the project as it is now."""
        self.clips.show(self.project, self.selected)
        rows = self._track_rows()
        if rows != self._rows:  # (a drag changes clips, not tracks: the headers stay)
            self._rows = rows
            self.rowsChanged.emit()
        self.redrawn.emit()

    def set_zoom(self, zoom: float) -> None:
        self.zoom = min(MAX_ZOOM, max(MIN_ZOOM, zoom))
        self.zoomChanged.emit()
        self.redrawn.emit()

    def set_playhead(self, t: float) -> None:
        self.playhead = max(0.0, t)
        self.playheadMoved.emit()
        self._changed("playhead")

    def clip_at(self, x: float, row: int) -> tuple[tl.Track, tl.Clip] | None:
        tracks = self.project.tracks
        if not 0 <= row < len(tracks):
            return None
        t = max(0.0, x / self.zoom)
        for c in reversed(tracks[row].clips):
            if c.start <= t <= c.end:
                return tracks[row], c
        return None

    # ── what QML reads ───────────────────────────────────────────────────────
    def _g_zoom(self) -> float:
        return self.zoom

    def _g_playhead(self) -> float:
        return self.playhead

    def _g_length(self) -> float:
        return max(self.project.duration, self.playhead) + 10

    def _g_rows(self) -> list[dict[str, Any]]:
        return self._rows

    def _track_rows(self) -> list[dict[str, Any]]:
        return [
            {
                "id": tr.id,
                "kind": tr.kind,
                "name": tr.name,
                "off": tr.muted if tr.kind == "audio" else tr.hidden,
            }
            for tr in self.project.tracks
        ]

    def _g_clips(self) -> QObject:
        return self.clips

    def _g_looks(self) -> QObject:
        return self.looks

    def _g_snap(self) -> float:
        return self._snapped

    def _g_selected(self) -> str:
        return self.selected or ""

    zoomValue = Property(float, _g_zoom, notify=zoomChanged)  # type: ignore[assignment]
    time = Property(float, _g_playhead, notify=playheadMoved)  # type: ignore[assignment]
    length = Property(float, _g_length, notify=redrawn)  # type: ignore[assignment]
    rows = Property("QVariantList", _g_rows, notify=rowsChanged)  # type: ignore[assignment]
    model = Property(QObject, _g_clips, constant=True)  # type: ignore[assignment]
    pictures = Property(QObject, _g_looks, constant=True)  # type: ignore[assignment]
    snapAt = Property(float, _g_snap, notify=redrawn)  # type: ignore[assignment]
    chosen = Property(str, _g_selected, notify=redrawn)  # type: ignore[assignment]

    # ── the mouse (x in pixels from time 0, the track's row) ─────────────────
    @Slot(float)
    def scrub(self, x: float) -> None:
        """The ruler pressed or dragged: the playhead goes there."""
        self.set_playhead(x / self.zoom)

    @Slot(float, int, result=str)
    def cursorAt(self, x: float, row: int) -> str:
        """ "trim" over a clip's end, "move" over the rest of it, else ""."""
        hit = self.clip_at(x, row)
        if hit is None:
            return ""
        c = hit[1]
        near = min(abs(x - c.start * self.zoom), abs(x - c.end * self.zoom))
        return "trim" if near <= EDGE else "move"

    @Slot(float, int)
    def press(self, x: float, row: int) -> None:
        hit = self.clip_at(x, row)
        if hit is None:
            self.selected = None
            self.redraw()
            self.set_playhead(x / self.zoom)
            self._changed("select")
            return
        _track, c = hit
        self.selected = c.id
        mode = "move"
        if abs(x - c.start * self.zoom) <= EDGE:
            mode = "left"
        elif abs(x - c.end * self.zoom) <= EDGE:
            mode = "right"
        self._before_edit()
        self._drag = _Drag(c.id, mode, x, c.start, c.duration, c.src_in)
        self.redraw()
        self._changed("select")

    @Slot(float, int)
    def motion(self, x: float, row: int) -> None:
        d = self._drag
        if d is None:
            return
        try:
            _track, c = self.project.find(d.clip_id)
        except KeyError:
            return
        dt = (x - d.x0) / self.zoom
        self._snapped = -1.0
        if d.mode == "move":
            start = max(0.0, d.start + dt)
            snapped = self._snap(start, c.id)
            end_snap = self._snap(start + d.length, c.id)
            c.start = snapped if snapped != start else max(0.0, end_snap - d.length)
            self._move_track(c, row)
        elif d.mode == "left":
            self._trim_left(c, d, dt)
        else:
            self._trim_right(c, d, dt)
        self.redraw()

    @Slot()
    def release(self) -> None:
        if self._drag is not None:
            self._drag = None
            self._snapped = -1.0
            self.project.sort()
            self.redraw()
            self._changed("edit")

    @Slot(int)
    def toggle(self, row: int) -> None:
        """A track's eye (or speaker) pressed: hide or show it (mute or not)."""
        if not 0 <= row < len(self.project.tracks):
            return
        track = self.project.tracks[row]
        self._before_edit()
        if track.kind == "audio":
            track.muted = not track.muted
        else:
            track.hidden = not track.hidden
        self.redraw()
        self._changed("edit")

    @Slot(float)
    def setViewWidth(self, width: float) -> None:
        self.view_width = width

    @Slot(float)
    def zoomBy(self, factor: float) -> None:
        self.set_zoom(self.zoom * factor)

    # ── dragging ─────────────────────────────────────────────────────────────
    def _snap(self, t: float, skip: str) -> float:
        points = [self.playhead, 0.0]
        points += [
            x
            for tr in self.project.tracks
            for c in tr.clips
            if c.id != skip
            for x in (c.start, c.end)
        ]
        best = min(points, key=lambda p: abs(p - t), default=t)
        if abs(best - t) * self.zoom <= SNAP:
            self._snapped = best
            return best
        return t

    def _move_track(self, c: tl.Clip, row: int) -> None:
        """Dragged over another track it fits on: it moves there."""
        tracks = self.project.tracks
        if not 0 <= row < len(tracks):
            return
        target = tracks[row]
        here, _c = self.project.find(c.id)
        if target is here or target.kind not in FITS.get(c.kind, ()):
            return
        here.clips.remove(c)
        target.clips.append(c)

    def _trim_left(self, c: tl.Clip, d: _Drag, dt: float) -> None:
        new_start = self._snap(max(0.0, d.start + dt), c.id)
        new_start = min(new_start, d.start + d.length - 0.1)
        moved = new_start - d.start
        if c.kind in ("image", "text"):
            c.length = d.length - moved
        else:
            c.src_in = max(0.0, d.src_in + moved * c.speed)
            new_start = d.start + (c.src_in - d.src_in) / c.speed
        c.start = new_start

    def _trim_right(self, c: tl.Clip, d: _Drag, dt: float) -> None:
        end = self._snap(d.start + d.length + dt, c.id)
        length = max(0.1, end - c.start)
        if c.kind in ("image", "text"):
            c.length = length
            return
        limit = c.src_duration or 1e9
        c.src_out = min(limit, c.src_in + length * c.speed)

    def find(self, clip_id: str) -> tl.Clip | None:
        with contextlib.suppress(KeyError):
            return self.project.find(clip_id)[1]
        return None
