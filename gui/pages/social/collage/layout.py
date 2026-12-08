"""The collage's layout: the layouts a person can pick (Auto, fixed grids from 2×1
up to 10×10, and picture-in-picture), fit or fill, and where each clip's place
is on the picture (the cells the layout editor draws).  Also the tick that draws
each clip's name on the collage."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Property, QObject

from core import grid
from core.i18n import Labels, t, t_or
from core.paths import temp_dir
from gui.kit.var import BooleanVar, StringVar
from gui.pages.social.collage.clips import Clip


@dataclass(frozen=True, slots=True)
class LayoutSpec:
    """A collage layout the user can pick."""

    label: str
    slots: int  # clips it takes (Auto: any number, at least 2)
    cols: int = 1
    rows: int = 1
    auto: bool = False  # Auto: the best grid for however many clips
    pip: bool = False  # main video with pictures-in-picture


LAYOUTS = {  # stable ids; labels are what the user sees
    "auto": LayoutSpec("Auto - best fit for any number of clips", 1, auto=True),
    "2x1": LayoutSpec("2×1 (Side by side)", 2, 2, 1),
    "1x2": LayoutSpec("1×2 (Stacked)", 2, 1, 2),
    "2x2": LayoutSpec("2×2 (Quad grid)", 4, 2, 2),
    "3x1": LayoutSpec("3×1 (Triple wide)", 3, 3, 1),
    "1x3": LayoutSpec("1×3 (Triple tall)", 3, 1, 3),
    "3x2": LayoutSpec("3×2 (Six pack)", 6, 3, 2),
    "3x3": LayoutSpec("3×3 (Nine grid)", 9, 3, 3),
    "4x4": LayoutSpec("4×4 (16 clips)", 16, 4, 4),
    "5x5": LayoutSpec("5×5 (25 clips)", 25, 5, 5),
    "6x6": LayoutSpec("6×6 (36 clips)", 36, 6, 6),
    "8x8": LayoutSpec("8×8 (64 clips)", 64, 8, 8),
    "10x10": LayoutSpec("10×10 (100 clips)", 100, 10, 10),
    "pip": LayoutSpec("Main video + 2 picture-in-picture", 3, 2, 2, pip=True),
}
#: how the layouts are shown (in the current language)
LAYOUT_LABELS = Labels("collage.layouts", {k: v.label for k, v in LAYOUTS.items()})
Rect = tuple[float, float, float, float]


class LayoutBox(QObject):
    """The layout (or Auto) and fit or fill."""

    page_part = True

    def __init__(self) -> None:
        super().__init__()
        self.var = StringVar(LAYOUT_LABELS["auto"])
        self.mode = StringVar("fit")

    def key(self) -> str:
        return LAYOUT_LABELS.code_of(self.var.get(), "auto")

    def spec(self) -> LayoutSpec:
        return LAYOUTS[self.key()]

    def clips(self, slots: list[Clip]) -> list[Clip]:
        """The clips the layout shows (all of them, or as many as it has spaces for)."""
        spec = self.spec()
        return slots[: grid.MAX_CLIPS] if spec.auto else slots[: spec.slots]

    def arrange(self, aspects: list[float], size: tuple[int, int], gap: int) -> grid.Layout:
        """Where clips of *aspects* go on a *size* picture *gap* apart."""
        spec = self.spec()
        w, h = size
        mode = self.mode.get()
        if spec.auto:
            return grid.best_layout(aspects, w, h, gap=gap, mode=mode)
        return grid.uniform(aspects, w, h, spec.cols, gap, mode == "fill")

    def places(self, slots: list[Clip], size: tuple[int, int], gap: int) -> tuple[list[Rect], str]:
        """Each place on the picture (in pixels of *size*, in clip order) and what the
        layout is, in words.  Places with no clip yet are shown 16:9 (Auto: 4 of them)."""
        spec = self.spec()
        W, H = size
        if spec.pip:
            sw, sh = W // 4 // 2 * 2, H // 4 // 2 * 2
            m = max(gap, H // 30)
            rects: list[Rect] = [
                (0.0, 0.0, float(W), float(H)),
                (float(W - sw - m), float(H - sh - m), float(sw), float(sh)),
                (float(W - sw - m), float(m), float(sw), float(sh)),
            ]
            return rects, t("collage.main_video_full_screen_the_others_in")
        clips = self.clips(slots)
        aspects = [s.aspect for s in clips] or [16 / 9] * (4 if spec.auto else spec.slots)
        if not spec.auto and len(aspects) < spec.slots:
            aspects += [16 / 9] * (spec.slots - len(aspects))
        lay = self.arrange(aspects, size, gap)
        words = lay.describe()
        if len(clips) > 16:
            words += "\n" + t_or(
                "collage.many_clips", "Many clips play at once - rendering will be slow."
            )
        return [(float(x), float(y), float(w), float(h)) for x, y, w, h in lay.rects], words

    # QML ─────────────────────────────────────────────────────────────────────
    def _g_layouts(self) -> list[str]:
        return list(LAYOUT_LABELS.values())

    def _g_var(self) -> QObject:
        return self.var

    def _g_mode(self) -> QObject:
        return self.mode

    choices = Property("QVariantList", _g_layouts, constant=True)  # type: ignore[assignment]
    choice = Property(QObject, _g_var, constant=True)  # type: ignore[assignment]
    fit = Property(QObject, _g_mode, constant=True)  # type: ignore[assignment]


class NamesBox(QObject):
    """Each clip's name on its picture: a tick (a clip's own name is typed on the
    layout)."""

    page_part = True

    def __init__(self, changed: Callable[[], object]) -> None:
        super().__init__()
        self.on = BooleanVar(False)
        self.on.trace_add("write", lambda *_: changed())

    def script(self, clips: list[Clip], placed: list[grid.Placed], canvas: grid.Canvas) -> str:
        """The names' subtitle file for the collage ("" when they're off)."""
        if not self.on.get():
            return ""
        names = {i: s.shown_name for i, s in enumerate(clips)}
        path = os.path.join(temp_dir("collage_names_"), "names.ass")
        return grid.names_script(placed, names, canvas).write(path)

    def _g_on(self) -> QObject:
        return self.on

    tick = Property(QObject, _g_on, constant=True)  # type: ignore[assignment]


__all__ = ["LAYOUTS", "LayoutBox", "NamesBox"]
