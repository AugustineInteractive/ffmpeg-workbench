"""Manual Crop's "Move the crop" part

The crop can glide from one place to another while the video plays (a pan
across a wide shot).  The box on the picture is the start or the end - the
person picks which one they are placing; both keep the same size.  This part
remembers both places; the page shows the other one as an outline.
"""

from __future__ import annotations

from collections.abc import Callable

from gui.kit.var import BooleanVar, IntVar, StringVar

#: the start and end places of the box, video pixels
Place = tuple[int, int]


class CropPan:
    """On or off, which end is being placed, and where each end is.
    *move_box(x, y)* puts the page's box at a place (its size kept)."""

    def __init__(self, move_box: Callable[[int, int], object]) -> None:
        self._move_box = move_box
        self.on_var = BooleanVar(False)
        self.which_var = StringVar("start")
        self.start_x, self.start_y = IntVar(0), IntVar(0)
        self.end_x, self.end_y = IntVar(0), IntVar(0)
        self.on_var.trace_add("write", lambda *_: self._switched())
        self.which_var.trace_add("write", lambda *_: self._show_which())

    # ── places ───────────────────────────────────────────────────────────────
    def _vars(self, which: str) -> tuple[IntVar, IntVar]:
        return (self.end_x, self.end_y) if which == "end" else (self.start_x, self.start_y)

    def place(self, which: str) -> Place:
        vx, vy = self._vars(which)
        return vx.get(), vy.get()

    def other(self) -> str | None:
        """The end not being placed (None while the crop stands still)."""
        if not self.on_var.get():
            return None
        return "start" if self.which_var.get() == "end" else "end"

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
            if self.which_var.get() != "start":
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
