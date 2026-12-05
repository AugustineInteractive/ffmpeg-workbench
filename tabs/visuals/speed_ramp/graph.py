"""
tabs/visuals/speed_ramp/graph.py  -  the Speed Ramper's curve: speed (on a
doubling scale) against the source's time, with the points marked.
"""

from __future__ import annotations

import math
import tkinter as tk
from collections.abc import Sequence

from core.ops import speed_ramp as sr_ops
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT


def draw_curve(c: tk.Canvas, pts: Sequence[sr_ops.Point], dur: float) -> None:
    """Draw the curve through *pts* (normalised) over *dur* seconds on *c*."""
    c.delete("all")
    w, h = max(c.winfo_width(), px(200)), int(c.cget("height"))
    left, right, edge = px(30), px(4), px(8)
    lo, hi = math.log2(sr_ops.MIN_SPEED), math.log2(sr_ops.MAX_SPEED)

    def y_of(speed: float) -> float:
        return h - edge - (math.log2(speed) - lo) / (hi - lo) * (h - 2 * edge)

    for ref in (0.25, 0.5, 1, 2, 4, 8):
        y = y_of(ref)
        c.create_line(
            left,
            y,
            w - right,
            y,
            fill="#333333" if ref != 1 else "#555555",
            dash=() if ref == 1 else px(2, 3),
            width=px(1),
        )
        c.create_text(px(4), y, text=f"{ref:g}×", anchor="w", fill="#777777", font=(MONO_FONT, 7))
    xy: list[float] = []
    steps = 200
    for i in range(steps + 1):
        tm = dur * i / steps
        xy += [left + (w - left - right) * i / steps, y_of(sr_ops.speed_at(pts, tm))]
    c.create_line(*xy, fill=CLR["accent"], width=px(2), smooth=False)
    for tm, sp in pts:
        x = left + (w - left - right) * tm / dur
        r = px(3)
        c.create_oval(x - r, y_of(sp) - r, x + r, y_of(sp) + r, fill=CLR["accent"], outline="")
