"""gui/kit/boxes.py - boxes drawn over a video and dragged (Manual Crop's crop,
Privacy Blur's regions, the Text Blurrer's finds).

The QML ``BoxOverlay`` (over a Preview) draws the boxes it is given, in video
pixels, and reports presses and drags in video pixels too; :class:`BoxDrag`
turns a drag into the box's new place with core/boxedit.py, so every page's
boxes move and resize alike (corners, any point of an edge, the inside).

    self.drag = BoxDrag()
    kind = self.drag.begin(box, x, y, grab=12, bounds=(vw, vh))   # None: missed it
    box = self.drag.to(x, y)                                       # while dragging
"""

from __future__ import annotations

from core import boxedit

Rect = boxedit.Rect


class BoxDrag:
    """One drag of one box."""

    def __init__(self) -> None:
        self._kind: str | None = None
        self._start: Rect = (0.0, 0.0, 0.0, 0.0)
        self._origin = (0.0, 0.0)
        self._bounds = (1.0, 1.0)
        self._ratio: tuple[float, float] | None = None
        self._minimum = 16.0

    @property
    def kind(self) -> str | None:
        """What the drag does: a corner ("tl"...), an edge ("t"...), "move", or None."""
        return self._kind

    def begin(
        self,
        box: Rect,
        x: float,
        y: float,
        *,
        grab: float,
        bounds: tuple[float, float],
        ratio: tuple[float, float] | None = None,
        minimum: float = 16,
    ) -> str | None:
        """A press at (x, y): which part of *box* it took (None: not the box)."""
        self._kind = boxedit.hit(box, x, y, grab)
        self._start, self._origin = box, (x, y)
        self._bounds, self._ratio, self._minimum = bounds, ratio, minimum
        return self._kind

    def to(self, x: float, y: float) -> Rect:
        """The box with the press moved to (x, y)."""
        if self._kind is None:
            return self._start
        dx, dy = x - self._origin[0], y - self._origin[1]
        return boxedit.drag(
            self._kind, self._start, dx, dy, self._bounds, self._ratio, self._minimum
        )

    def end(self) -> None:
        self._kind = None
