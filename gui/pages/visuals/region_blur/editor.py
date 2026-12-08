"""Privacy Blur: the regions drawn on the preview, and editing them there - drag
on empty picture for a new one, drag a region to move it, the chosen one's edges
and corners to resize it.  Everything here is in the video's pixels (the QML's
BoxOverlay turns the pointer into them); the regions keep shares of the frame."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import boxedit
from core.ops.region_blur import Region
from gui.kit.boxes import BoxDrag

#: a followed region's mark beside its number
FOLLOWED = " ◉"


@dataclass
class _Drag:
    """A press on the preview: drawing a new region (the box so far), or moving /
    resizing region *index* (its box *before*, in shares of the frame)."""

    start: tuple[float, float]
    rect: boxedit.Rect | None = None  # a new region, in video pixels
    index: int | None = None
    before: boxedit.Rect = (0.0, 0.0, 0.0, 0.0)
    live: boxedit.Rect | None = None  # where the region is while dragged (shares)


class RegionEditor(QObject):
    """The regions on the preview.  *at()* is the time shown, *size()* the video's
    size; *selected()* / *select(i)* the list's choice; *add(region)* a new one;
    *moved(i)* after region *i* changed."""

    page_part = True
    changed = Signal()

    def __init__(
        self,
        regions: list[Region],
        *,
        at: Callable[[], float],
        size: Callable[[], tuple[int, int]],
        selected: Callable[[], int | None],
        select: Callable[[int], object],
        add: Callable[[Region], object],
        moved: Callable[[int], object],
    ) -> None:
        super().__init__()
        self.regions = regions
        self._at, self._size = at, size
        self._selected, self._select = selected, select
        self._add, self._moved = add, moved
        self._drag = BoxDrag()
        self.drag_now: _Drag | None = None

    def draw(self) -> None:
        self.changed.emit()

    # ── what the QML draws ───────────────────────────────────────────────────
    def _g_boxes(self) -> list[dict[str, Any]]:
        vw, vh = self._size()
        sel, now = self._selected(), self._at()
        out: list[dict[str, Any]] = []
        for i, region in enumerate(self.regions):
            live = self.drag_now.live if self.drag_now and self.drag_now.index == i else None
            x, y, w, h = live or region.at(now)
            shown = region.start <= now + 0.04 and (region.end is None or now <= region.end)
            box = {
                "x": x * vw,
                "y": y * vh,
                "w": w * vw,
                "h": h * vh,
                "selected": i == sel,
                "label": f"{i + 1}{FOLLOWED if region.track else ''}",
                "oval": region.shape == "oval",
                "tone": "accent" if i == sel else "warn",
                "edges": i == sel,
                "faint": not shown and i != sel,
            }
            out.append(box)
        if sel is not None and 0 <= sel < len(out):  # the chosen one on top
            out.append(out.pop(sel))
        if self.drag_now and self.drag_now.rect:
            x, y, w, h = self.drag_now.rect
            out.append({"x": x, "y": y, "w": w, "h": h, "tone": "white", "edges": False})
        return out

    def _g_vw(self) -> int:
        return self._size()[0]

    def _g_vh(self) -> int:
        return self._size()[1]

    boxes = Property("QVariantList", _g_boxes, notify=changed)  # type: ignore[assignment]
    videoWidth = Property(int, _g_vw, notify=changed)  # type: ignore[assignment]
    videoHeight = Property(int, _g_vh, notify=changed)  # type: ignore[assignment]

    # ── where things are ─────────────────────────────────────────────────────
    def on_canvas(self, region: Region) -> boxedit.Rect:
        """*region*'s box now, in video pixels."""
        vw, vh = self._size()
        rx, ry, rw, rh = region.at(self._at())
        return (rx * vw, ry * vh, rw * vw, rh * vh)

    def _grabbed(self, x: float, y: float, grab: float) -> tuple[int, str] | None:
        """The region and part of it under the pointer: the selected region's
        handles and edges first, then the inside of any region (topmost first)."""
        sel = self._selected()
        if sel is not None and 0 <= sel < len(self.regions):
            part = boxedit.hit(self.on_canvas(self.regions[sel]), x, y, grab)
            if part:
                return sel, part
        for i in reversed(range(len(self.regions))):
            if boxedit.hit(self.on_canvas(self.regions[i]), x, y, 0) == "move":
                return i, "move"
        return None

    # ── the pointer ──────────────────────────────────────────────────────────
    @Slot(float, float, float)
    def press(self, x: float, y: float, grab: float = 8.0) -> None:
        grabbed = self._grabbed(x, y, grab)
        if grabbed is None:
            self.drag_now = _Drag((x, y))  # draw a new region
            return
        index, part = grabbed
        if index != self._selected():
            self._select(index)
        r = self.regions[index]
        vw, vh = self._size()
        self._drag.begin(
            self.on_canvas(r),
            x,
            y,
            grab=grab if part != "move" else 0,
            bounds=(vw, vh),
            minimum=max(2.0, 0.01 * min(vw, vh)),
        )
        self.drag_now = _Drag((x, y), index=index, before=r.at(self._at()))
        self.draw()

    @Slot(float, float)
    def drag_to(self, x: float, y: float) -> None:
        drag = self.drag_now
        if drag is None:
            return
        vw, vh = self._size()
        x, y = min(max(0.0, x), vw), min(max(0.0, y), vh)
        if drag.index is None:
            sx, sy = drag.start
            drag.rect = (min(sx, x), min(sy, y), abs(x - sx), abs(y - sy))
        else:
            px, py, pw, ph = self._drag.to(x, y)
            drag.live = (px / vw, py / vh, pw / vw, ph / vh)
        self.draw()

    @Slot()
    def release(self) -> None:
        drag, self.drag_now = self.drag_now, None
        self._drag.end()
        if drag and drag.index is not None:  # moved or resized: relabel and redraw the blur
            if drag.live is not None:
                r = self.regions[drag.index]
                r.x, r.y, r.w, r.h = drag.live
                self._shift_track(r, drag.before)
                self._moved(drag.index)
            self.draw()
            return
        if drag and drag.rect:
            vw, vh = self._size()
            x, y, w, h = drag.rect
            if w / vw > 0.01 and h / vh > 0.01:
                self._add(Region(x / vw, y / vh, w / vw, h / vh))
        self.draw()

    @Slot(float, float)
    def hover(self, _x: float, _y: float) -> None:
        """(The pointer over the picture: the overlay's cursor says enough.)"""

    @Slot()
    def leave(self) -> None:
        """(The pointer left the picture.)"""

    @staticmethod
    def _shift_track(r: Region, before: boxedit.Rect) -> None:
        """A followed box moved or resized by hand: its whole path moves and
        grows with it."""
        if not r.track:
            return
        ox, oy, ow, oh = before
        dx = (r.x + r.w / 2) - (ox + ow / 2)
        dy = (r.y + r.h / 2) - (oy + oh / 2)
        sw, sh = r.w / max(ow, 1e-4), r.h / max(oh, 1e-4)
        for p in r.track:
            p[1], p[2], p[3], p[4] = p[1] + dx, p[2] + dy, p[3] * sw, p[4] * sh
