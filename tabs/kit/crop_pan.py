"""
tabs/kit/crop_pan.py  -  Manual Crop's "Move the crop" box

The crop can glide from one place to another while the video plays (a pan
across a wide shot).  The box on the picture is the start or the end - the
person picks which one they are placing; both keep the same size.  This part
remembers both places and draws the other one as a dashed outline.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR

#: the start and end places of the box, video pixels
Place = tuple[int, int]


class CropPan:
    """The "Move the crop" box: on or off, which end is being placed, and where
    each end is.  *move_box(x, y)* puts the page's box at a place (its size kept)."""

    def __init__(self, parent: tk.Misc, move_box: Callable[[int, int], object]) -> None:
        self._move_box = move_box
        self.on_var = tk.BooleanVar(value=False)
        self.which_var = tk.StringVar(value="start")
        self.start_x, self.start_y = tk.IntVar(value=0), tk.IntVar(value=0)
        self.end_x, self.end_y = tk.IntVar(value=0), tk.IntVar(value=0)
        self.frame = tk.LabelFrame(
            parent, text=f"  {t('crop.pan_section')}  ", padx=px(8), pady=px(4)
        )
        tk.Checkbutton(
            self.frame, text=t("crop.pan_on"), variable=self.on_var, command=self._switched
        ).pack(anchor="w")
        row = tk.Frame(self.frame)
        row.pack(fill="x")
        tk.Label(row, text=t("crop.pan_placing")).pack(side="left")
        for value, key in (("start", "crop.pan_start"), ("end", "crop.pan_end")):
            tk.Radiobutton(
                row, text=t(key), value=value, variable=self.which_var, command=self._show_which
            ).pack(side="left")

    # ── places ───────────────────────────────────────────────────────────────

    def _vars(self, which: str) -> tuple[tk.IntVar, tk.IntVar]:
        return (self.end_x, self.end_y) if which == "end" else (self.start_x, self.start_y)

    def place(self, which: str) -> Place:
        vx, vy = self._vars(which)
        return vx.get(), vy.get()

    def track(self, x: int, y: int) -> None:
        """The box moved to (x, y): that is now the place being edited (both, when
        the crop doesn't move)."""
        for which in ("start", "end"):
            if which == self.which_var.get() or not self.on_var.get():
                vx, vy = self._vars(which)
                vx.set(x)
                vy.set(y)

    def _switched(self) -> None:
        """Turned off: the box shows (and is) the start again."""
        if not self.on_var.get() and self.which_var.get() == "end":
            self.which_var.set("start")
            self._move_box(*self.place("start"))

    def _show_which(self) -> None:
        if not self.on_var.get():  # one place only: nothing to switch between
            self.which_var.set("start")
            return
        self._move_box(*self.place(self.which_var.get()))

    def reset(self) -> None:
        """A new video (or Reset): the crop stands still again."""
        self.on_var.set(False)
        self.which_var.set("start")

    def path(self, live: Place, room: Place) -> tuple[Place, Place | None]:
        """(start, end) for the render - *live* is where the box is now, *room*
        the furthest a corner may go (frame minus box); end None when the crop
        doesn't move."""
        if not self.on_var.get():
            return live, None
        here = self.which_var.get()
        start = live if here == "start" else self.place("start")
        end = live if here == "end" else self.place("end")
        start, end = ((min(max(0, x), room[0]), min(max(0, y), room[1])) for x, y in (start, end))
        return start, (end if end != start else None)

    def draw_other(
        self, canvas: tk.Canvas, view: tuple[float, float, float], size: tuple[int, int]
    ) -> None:
        """The end not being placed, as a dashed outline (with its name)."""
        if not self.on_var.get():
            return
        other = "start" if self.which_var.get() == "end" else "end"
        (x, y), (w, h) = self.place(other), size
        s, ox, oy = view
        x1, y1 = ox + x * s, oy + y * s
        canvas.create_rectangle(
            x1, y1, x1 + w * s, y1 + h * s, outline=CLR["accent"], dash=px(6, 4), width=px(1)
        )
        canvas.create_text(
            x1 + px(4),
            y1 + px(4),
            text=t(f"crop.pan_{other}"),
            anchor="nw",
            fill=CLR["accent"],
        )
