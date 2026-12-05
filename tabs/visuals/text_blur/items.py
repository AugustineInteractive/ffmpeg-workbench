"""Text Blurrer: what can be hidden - each box found (or drawn), how it's hidden,
and where it is in words."""

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass, field
from enum import StrEnum

from core.i18n import Labels, t
from core.ops import text_remove as trm
from tabs.kit import boxedit

PW, PH = 560, 315


class Hide(StrEnum):
    """How a chosen box is hidden (core/ops/region_blur.KINDS)."""

    BLUR = "blur"
    PIXELATE = "pixelate"
    BOX = "box"
    #: the letters filled in from the picture around them (core/ops/text_remove.py):
    FILL = "fill"  # quick, by FFmpeg (a soft patch may show)
    REMOVE = "remove"  # best quality, frame by frame with the Vision pack (core/vision/textfill.py)


HIDE_LABELS = Labels(
    "text_blur.hide",
    {
        "blur": "Blur (quick)",
        "pixelate": "Pixelate (quick)",
        "box": "Black box (quick)",
        "fill": "Remove - quick fill (a soft patch may show)",
        "remove": "Remove - best quality (takes longer)",
    },
)
Key = tuple[trm.Box, float, float]  # a box in pixels, start, end: one letter mask


@dataclass(eq=False)
class Item:
    """One thing to maybe blur: its box (fractions, already with a margin
    added at render), when it's on screen, and whether it's chosen."""

    x: float
    y: float
    w: float
    h: float
    start: float
    end: float | None
    textlike: bool
    sure: bool
    by_hand: bool = False
    chosen: tk.BooleanVar = field(default_factory=lambda: tk.BooleanVar(value=False))

    def box(self) -> boxedit.Rect:
        return (self.x, self.y, self.w, self.h)

    def on_screen(self, at: float) -> bool:
        return self.start - 0.05 <= at and (self.end is None or at <= self.end + 0.05)


def clock(seconds: float) -> str:
    """0:07, 1:23, 1:02:03 - to the second, like a video player shows."""
    s = round(seconds)
    h, rest = divmod(s, 3600)
    m, sec = divmod(rest, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def where(x: float, y: float, w: float, h: float) -> str:
    """Where on the picture, in words: "top left", "middle", "bottom right"..."""
    cx, cy = x + w / 2, y + h / 2
    row = "top" if cy < 1 / 3 else ("bottom" if cy > 2 / 3 else "middle")
    col = "left" if cx < 1 / 3 else ("right" if cx > 2 / 3 else "centre")
    if row == "middle" and col == "centre":
        return t("text_blur.where.middle")
    return t(f"text_blur.where.{row}_{col}")


@dataclass
class Press:
    """A press on the preview: on item *index* (part = boxedit.hit), or drawing a new box."""

    at: tuple[int, int]
    index: int | None = None
    part: str = ""
    before: boxedit.Rect = (0.0, 0.0, 0.0, 0.0)
    moved: bool = False
    rect: tuple[int, int, int, int] | None = None  # a new box being drawn
