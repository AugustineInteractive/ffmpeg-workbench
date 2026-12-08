"""Text Blurrer: the boxes on the preview - outlined while on screen, chosen
with a click, moved or resized by their handles, or drawn by hand.  In the
video's pixels (the QML's BoxOverlay turns the pointer into them); the items
keep shares of the frame."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import boxedit
from core.i18n import t
from gui.kit.boxes import BoxDrag
from gui.pages.visuals.text_blur.items import Item


@dataclass
class Press:
    """A press on the preview: on item *index* (part = boxedit.hit), or drawing a new box."""

    at: tuple[float, float]
    grab: float
    index: int | None = None
    part: str = ""
    moved: bool = False
    rect: boxedit.Rect | None = None  # a new box being drawn (video pixels)


class BoxPicker(QObject):
    """The boxes over the preview at *at()* seconds: *items()* all of them,
    *shown()* the indexes listed; *showing_result()* when the preview already
    shows them hidden; *changed()* after one is chosen, left or added; *size()*
    the video's size."""

    page_part = True
    redraw = Signal()

    def __init__(
        self,
        *,
        at: Callable[[], float],
        size: Callable[[], tuple[int, int]],
        items: Callable[[], list[Item]],
        shown: Callable[[], list[int]],
        showing_result: Callable[[], bool],
        changed: Callable[[], object],
    ) -> None:
        super().__init__()
        self._at, self._size = at, size
        self._items = items
        self._shown = shown
        self._showing_result = showing_result
        self._changed = changed
        self.active: int | None = None  # the item whose handles show
        self.press_now: Press | None = None
        self.hovered: int | None = None  # the item a click would pick
        self._drag = BoxDrag()

    def draw(self) -> None:
        self.redraw.emit()

    # ── what the QML draws ───────────────────────────────────────────────────
    def _style(self, i: int, it: Item) -> dict[str, Any]:
        hovered, handles = i == self.hovered, i == self.active and it.chosen
        tone = "accent" if it.chosen else ("warn" if it.sure or it.by_hand else "dim")
        style: dict[str, Any] = {
            "tone": "white" if hovered else tone,
            "selected": it.chosen or hovered,
            "strong": it.chosen and not self._showing_result(),  # what will be hidden
            "faint": not it.chosen and not hovered,
            "edges": handles,
            "hand": not handles,
        }
        if hovered and i != self.active:  # say what a click does, beside it
            style["tip"] = t(
                "text_blur.click_to_unblur" if it.chosen else "text_blur.click_to_blur"
            )
        return style

    def _g_boxes(self) -> list[dict[str, Any]]:
        vw, vh = self._size()
        at = self._at()
        items = self._items()
        out: list[dict[str, Any]] = []
        top: list[dict[str, Any]] = []
        for n, i in enumerate(self._shown(), 1):
            it = items[i]
            if not it.on_screen(at):
                continue
            box = {"x": it.x * vw, "y": it.y * vh, "w": it.w * vw, "h": it.h * vh, "label": str(n)}
            box.update(self._style(i, it))
            (top if i in (self.active, self.hovered) else out).append(box)
        out += top  # the one being worked on, on top
        p = self.press_now
        if p is not None and p.rect is not None:
            x, y, w, h = p.rect
            out.append({"x": x, "y": y, "w": w, "h": h, "tone": "white", "edges": False})
        return out

    def _g_vw(self) -> int:
        return self._size()[0]

    def _g_vh(self) -> int:
        return self._size()[1]

    boxes = Property("QVariantList", _g_boxes, notify=redraw)  # type: ignore[assignment]
    videoWidth = Property(int, _g_vw, notify=redraw)  # type: ignore[assignment]
    videoHeight = Property(int, _g_vh, notify=redraw)  # type: ignore[assignment]

    # ── where things are ─────────────────────────────────────────────────────
    def on_canvas(self, it: Item) -> boxedit.Rect:
        """*it*'s box in video pixels."""
        vw, vh = self._size()
        return (it.x * vw, it.y * vh, it.w * vw, it.h * vh)

    def under(self, x: float, y: float, grab: float) -> tuple[int, str] | None:
        """The item (and part of it) under the pointer: the active item's handles
        first, then the inside of any item on screen now (smallest first)."""
        at, items = self._at(), self._items()
        if self.active is not None and self.active < len(items):
            it = items[self.active]
            if it.chosen and it.on_screen(at):
                part = boxedit.hit(self.on_canvas(it), x, y, grab)
                if part:
                    return self.active, part
        hits: list[tuple[float, int]] = []
        for i in self._shown():
            it = items[i]
            if it.on_screen(at) and boxedit.hit(self.on_canvas(it), x, y, 0) == "move":
                hits.append((it.w * it.h, i))
        return (min(hits)[1], "move") if hits else None

    # ── the pointer ──────────────────────────────────────────────────────────
    @Slot(float, float)
    def hover(self, x: float, y: float) -> None:
        if self.press_now is not None:
            return
        under = self.under(x, y, 0)
        hovered = under[0] if under else None
        if hovered != self.hovered:
            self.hovered = hovered
            self.draw()

    @Slot()
    def leave(self) -> None:
        if self.hovered is not None and self.press_now is None:
            self.hovered = None
            self.draw()

    @Slot(float, float, float)
    def press(self, x: float, y: float, grab: float = 8.0) -> None:
        under = self.under(x, y, grab)
        if under is None:
            self.press_now = Press((x, y), grab)
            return
        index, part = under
        vw, vh = self._size()
        self._drag.begin(
            self.on_canvas(self._items()[index]),
            x,
            y,
            grab=grab if part != "move" else 0,
            bounds=(vw, vh),
            minimum=max(2.0, 0.01 * min(vw, vh)),
        )
        self.press_now = Press((x, y), grab, index, part)

    @Slot(float, float)
    def drag_to(self, x: float, y: float) -> None:
        p = self.press_now
        if p is None:
            return
        vw, vh = self._size()
        x, y = min(max(0.0, x), vw), min(max(0.0, y), vh)
        sx, sy = p.at
        if abs(x - sx) + abs(y - sy) > p.grab * 0.4:  # a few pixels on screen: not a click
            p.moved = True
        if not p.moved:
            return
        if p.index is None:
            p.rect = (min(sx, x), min(sy, y), abs(x - sx), abs(y - sy))
        else:
            it = self._items()[p.index]
            it.chosen = True  # moving or resizing it means it's wanted
            self.active = p.index
            px, py, pw, ph = self._drag.to(x, y)
            it.x, it.y, it.w, it.h = px / vw, py / vh, pw / vw, ph / vh
        self.draw()

    @Slot()
    def release(self) -> None:
        p, self.press_now = self.press_now, None
        self._drag.end()
        if p is None:
            return
        if p.index is not None:
            if not p.moved:  # a click: choose it, or leave it
                it = self._items()[p.index]
                it.chosen = not it.chosen
                self.active = p.index if it.chosen else None
            self._changed()
            return
        if p.rect:
            self.add_by_hand(p.rect)
        self.draw()

    def add_by_hand(self, rect: boxedit.Rect) -> None:
        vw, vh = self._size()
        x, y, w, h = rect[0] / vw, rect[1] / vh, rect[2] / vw, rect[3] / vh
        if w < 0.01 or h < 0.01:
            return
        it = Item(x, y, w, h, 0.0, None, textlike=True, sure=True, by_hand=True, chosen=True)
        self._items().append(it)
        self.active = len(self._items()) - 1
        self._changed()
