"""Text Blurrer: the boxes on the preview - outlined while on screen, chosen
with a click, moved or resized by their handles, or drawn by hand."""

from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable

from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit import boxedit
from tabs.visuals.text_blur.items import Item, Press
from tabs.widgets import FramePreview


class BoxPicker:
    """The boxes over *preview* at the time in *pos*: *items()* all of them,
    *shown()* the indexes listed; *showing_result()* when the preview already
    shows them hidden; *changed()* after one is chosen, left or added."""

    def __init__(
        self,
        preview: FramePreview,
        pos: tk.DoubleVar,
        items: Callable[[], list[Item]],
        shown: Callable[[], list[int]],
        showing_result: Callable[[], bool],
        changed: Callable[[], object],
    ) -> None:
        self._preview = preview
        self._at = lambda: float(pos.get())  # where the preview is (seconds)
        self._items = items
        self._shown = shown
        self._showing_result = showing_result
        self._changed = changed
        self.active: int | None = None  # the item whose handles show
        self.press: Press | None = None
        self.hovered: int | None = None  # the item a click would pick
        preview.after_draw = self.draw
        c = preview.canvas
        c.config(cursor="crosshair")
        c.bind("<ButtonPress-1>", self.on_press)
        c.bind("<B1-Motion>", self.on_drag)
        c.bind("<ButtonRelease-1>", self.on_release)
        c.bind("<Motion>", self.on_hover)
        c.bind("<Leave>", self.on_leave)

    def on_canvas(self, it: Item) -> boxedit.Rect | None:
        box = self._preview.image_box()
        if box is None:
            return None
        x0, y0, bw, bh = box
        return (x0 + it.x * bw, y0 + it.y * bh, it.w * bw, it.h * bh)

    def draw(self) -> None:
        c = self._preview.canvas
        c.delete("find")
        at = self._at()
        for n, i in enumerate(self._shown(), 1):
            it = self._items()[i]
            rect = self.on_canvas(it)
            if rect is None or not it.on_screen(at):
                continue
            x, y, w, h = rect
            chosen = it.chosen.get()
            hovered = i == self.hovered
            colour = (
                CLR["accent"]
                if chosen
                else (CLR["orange"] if it.sure or it.by_hand else CLR["fgdim"])
            )
            if hovered:
                colour = "#FFFFFF"
            if chosen and not self._showing_result():  # no live result: show what will be hidden
                c.create_rectangle(
                    x, y, x + w, y + h, fill=colour, stipple="gray25", outline="", tags="find"
                )
            c.create_rectangle(
                x, y, x + w, y + h, outline=colour, width=px(3 if hovered else 2 if chosen else 1),
                dash=() if chosen or hovered else px(4, 3), tags="find",
            )  # fmt: skip
            c.create_text(
                x + px(3), y - px(1), text=str(n), anchor="sw", fill=colour,
                font=(UI_FONT, 9, "bold"), tags="find",
            )  # fmt: skip
            if hovered and i != self.active:  # say what a click does, inside the picture
                tip = t("text_blur.click_to_unblur") if chosen else t("text_blur.click_to_blur")
                ty = y + h + px(4) if y + h + px(20) < c.winfo_height() else y - px(18)
                label = c.create_text(
                    x, ty, text=tip, anchor="nw", fill="#FFFFFF", font=(UI_FONT, 9, "bold"),
                    tags="find",
                )  # fmt: skip
                bx = c.bbox(label)
                if bx:
                    back = c.create_rectangle(
                        bx[0] - px(3), bx[1] - px(1), bx[2] + px(3), bx[3] + px(1),
                        fill="#000000", outline="", tags="find",
                    )  # fmt: skip
                    c.tag_lower(back, label)
            if i == self.active and chosen:
                boxedit.draw(c, x, y, x + w, y + h, colour, px(5), tag="find")
        if self.press and self.press.rect:
            a, b, cc, d = self.press.rect
            c.create_rectangle(
                a, b, cc, d, outline="white", width=px(1), dash=px(3, 3), tags="find"
            )

    def under(self, ex: int, ey: int) -> tuple[int, str] | None:
        """The item (and part of it) under the pointer: the active item's handles
        first, then the inside of any item on screen now (smallest first)."""
        at = self._at()
        if self.active is not None and self.active < len(self._items()):
            it = self._items()[self.active]
            rect = self.on_canvas(it)
            if rect and it.chosen.get() and it.on_screen(at):
                part = boxedit.hit(rect, ex, ey, px(7))
                if part:
                    return self.active, part
        hits: list[tuple[float, int]] = []
        for i in self._shown():
            it = self._items()[i]
            rect = self.on_canvas(it)
            if rect and it.on_screen(at) and boxedit.hit(rect, ex, ey, 0) == "move":
                hits.append((it.w * it.h, i))
        return (min(hits)[1], "move") if hits else None

    def on_hover(self, ev: tk.Event[tk.Misc]) -> None:
        if self.press is None:
            under = self.under(ev.x, ev.y)
            hovered = under[0] if under else None
            if hovered != self.hovered:
                self.hovered = hovered
                self.draw()
            part = under[1] if under else None
            if under and part == "move" and under[0] != self.active:
                part = "hand"  # a click chooses it
            boxedit.set_cursor(self._preview.canvas, part if part != "hand" else None, "crosshair")
            if part == "hand":
                with contextlib.suppress(tk.TclError):
                    self._preview.canvas.configure(cursor="hand2")

    def on_leave(self, _ev: tk.Event[tk.Misc]) -> None:
        if self.hovered is not None and self.press is None:
            self.hovered = None
            self.draw()

    def on_press(self, ev: tk.Event[tk.Misc]) -> None:
        if self._preview.image_box() is None:
            return
        under = self.under(ev.x, ev.y)
        if under is None:
            self.press = Press((ev.x, ev.y))
            return
        index, part = under
        self.press = Press((ev.x, ev.y), index, part, self._items()[index].box())

    def on_drag(self, ev: tk.Event[tk.Misc]) -> None:
        p, box = self.press, self._preview.image_box()
        if p is None or box is None:
            return
        sx, sy = p.at
        if abs(ev.x - sx) + abs(ev.y - sy) > px(4):
            p.moved = True
        if not p.moved:
            return
        if p.index is None:
            p.rect = (min(sx, ev.x), min(sy, ev.y), max(sx, ev.x), max(sy, ev.y))
        else:
            _x0, _y0, bw, bh = box
            it = self._items()[p.index]
            it.chosen.set(True)  # moving or resizing it means it's wanted
            self.active = p.index
            it.x, it.y, it.w, it.h = boxedit.drag(
                p.part, p.before, (ev.x - sx) / bw, (ev.y - sy) / bh, (1.0, 1.0), minimum=0.01
            )
        self.draw()

    def on_release(self, _ev: tk.Event[tk.Misc]) -> None:
        p, self.press = self.press, None
        if p is None:
            return
        if p.index is not None:
            if not p.moved:  # a click: choose it, or leave it
                it = self._items()[p.index]
                it.chosen.set(not it.chosen.get())
                self.active = p.index if it.chosen.get() else None
            self._changed()
            return
        if p.rect:
            self.add_by_hand(p.rect)
        self.draw()

    def add_by_hand(self, rect: tuple[int, int, int, int]) -> None:
        box = self._preview.image_box()
        if box is None:
            return
        x0, y0, bw, bh = box
        a, b, c, d = rect
        x, y = max(0.0, (a - x0) / bw), max(0.0, (b - y0) / bh)
        w, h = min(1.0, (c - x0) / bw) - x, min(1.0, (d - y0) / bh) - y
        if w < 0.01 or h < 0.01:
            return
        it = Item(x, y, w, h, 0.0, None, textlike=True, sure=True, by_hand=True)
        it.chosen.set(True)
        self._items().append(it)
        self.active = len(self._items()) - 1
        self._changed()
