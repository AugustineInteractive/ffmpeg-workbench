"""
tabs/social/collage/layout.py  -  The collage's layout: the "Grid layout" box

The layouts a person can pick (Auto, fixed grids from 2×1 up to 10×10, and
picture-in-picture), fit or fill, and a small picture of the result with
the clips' names (or numbers, when the spaces are small) in their places.
Also the tick that draws each clip's name on the collage.
"""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from tkinter import ttk

from core import grid
from core.i18n import Labels, t, t_or
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT, add_tooltip
from tabs.social.collage.clips import Slot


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


def _colour(i: int) -> str:
    """Space *i*'s colour in the layout's picture."""
    colours = (
        CLR["accent"],
        CLR["green"],
        CLR["orange"],
        CLR.get("pink", "#E91E63"),
        "#9C27B0",
        "#00BCD4",
        "#FF5722",
        "#8BC34A",
        "#FFC107",
    )
    return colours[i % len(colours)]


class LayoutBox:
    """The "Grid layout" box: the layout (or Auto), fit or fill, what it means,
    and a small picture of it (*changed* after a choice)."""

    def __init__(self, page: tk.Misc, changed: Callable[[], object]) -> None:
        layout_lf = tk.LabelFrame(
            page,
            text=f"  {t('collage.grid_layout_section')}  ",
            padx=px(15),
            pady=px(8),
            font=(UI_FONT, 9, "bold"),
        )
        layout_lf.pack(fill="x", padx=px(20), pady=px(10, 6))
        left = tk.Frame(layout_lf)
        left.pack(side="left", fill="y")
        self.var = tk.StringVar(value=LAYOUT_LABELS["auto"])
        lb = ttk.Combobox(
            left,
            textvariable=self.var,
            values=list(LAYOUT_LABELS.values()),
            state="readonly",
            width=40,
        )
        lb.pack(anchor="w")
        lb.bind("<<ComboboxSelected>>", lambda _e: changed())
        self.mode = tk.StringVar(value="fit")
        tk.Radiobutton(
            left,
            text=t("collage.show_whole_clips_bars_where_shapes_differ"),
            variable=self.mode,
            value="fit",
            command=changed,
        ).pack(anchor="w", pady=px(6, 0))
        tk.Radiobutton(
            left,
            text=t("collage.fill_each_space_crop_the_edges"),
            variable=self.mode,
            value="fill",
            command=changed,
        ).pack(anchor="w")
        self._label = tk.Label(left, text="", fg=CLR["accent"], justify="left", wraplength=px(330))
        self._label.pack(anchor="w", pady=px(6, 0))
        self.canvas = tk.Canvas(
            layout_lf, bg=CLR["console_bg"], width=px(320), height=px(180), highlightthickness=0
        )
        self.canvas.pack(side="right", padx=px(10), pady=px(4))

    def key(self) -> str:
        return LAYOUT_LABELS.code_of(self.var.get(), "auto")

    def clips(self, slots: list[Slot]) -> list[Slot]:
        """The clips the layout shows (all of them, or as many as it has spaces for)."""
        key = self.key()
        spec = LAYOUTS[key]
        if spec.auto:
            return slots[: grid.MAX_CLIPS]
        return slots[: spec.slots]

    def arrange(self, aspects: list[float], size: tuple[int, int], gap: int) -> grid.Layout:
        """Where clips of *aspects* go on a *size* picture *gap* apart."""
        key = self.key()
        spec = LAYOUTS[key]
        w, h = size
        mode = self.mode.get()
        if spec.auto:
            return grid.best_layout(aspects, w, h, gap=gap, mode=mode)
        return grid.uniform(aspects, w, h, spec.cols, gap, mode == "fill")

    def draw(self, slots: list[Slot], size: tuple[int, int], gap: int) -> None:
        """The layout, small, with the clips' names in their spaces."""
        c = self.canvas
        c.delete("all")
        key = self.key()
        spec = LAYOUTS[key]
        W, H = size
        cw, ch = px(320), px(180)
        scale = min(cw / W, ch / H)
        ox, oy = (cw - W * scale) / 2, (ch - H * scale) / 2
        c.create_rectangle(ox, oy, ox + W * scale, oy + H * scale, outline="#444444", width=px(1))
        if spec.pip:
            self._label.config(text=t("collage.main_video_full_screen_the_others_in"))
            return
        clips = self.clips(slots)
        aspects = [s.aspect for s in clips] or [16 / 9] * (4 if spec.auto else spec.slots)
        if not spec.auto and len(aspects) < spec.slots:
            aspects += [16 / 9] * (spec.slots - len(aspects))
        try:
            lay = self.arrange(aspects, size, gap)
        except ValueError:
            return
        for i, rect in enumerate(lay.rects):
            name = clips[i].name if i < len(clips) else ""
            self._tile(i, rect, name, (ox, oy, scale))
        extra = ""
        if len(clips) > 16:
            extra = "\n" + t_or(
                "collage.many_clips", "Many clips play at once - rendering will be slow."
            )
        self._label.config(text=lay.describe() + extra)

    def _tile(self, i: int, rect: grid.Rect, name: str, at: tuple[float, float, float]) -> None:
        """Clip *i*'s space in the picture: its name when there's room, its
        number when there's a little, nothing in a tiny one."""
        ox, oy, scale = at
        x, y, w, h = rect
        x1, y1, sw, sh = ox + x * scale, oy + y * scale, w * scale, h * scale
        self.canvas.create_rectangle(
            x1,
            y1,
            x1 + sw,
            y1 + sh,
            fill=_colour(i),
            outline="#222222",
            width=px(1),
        )
        if sw < px(14) or sh < px(9):
            return
        text = name[:10] if name and sw >= px(60) else f"#{i + 1}" if sw >= px(26) else str(i + 1)
        self.canvas.create_text(
            x1 + sw / 2, y1 + sh / 2, text=text, fill="white", font=(UI_FONT, 7, "bold")
        )


class NamesBox:
    """Each clip's name on its picture: a tick (a clip's own name is typed by
    double-clicking it in the list)."""

    def __init__(self, parent: tk.Misc) -> None:
        row = tk.Frame(parent)
        row.pack(fill="x", pady=px(2))
        self.on = tk.BooleanVar(value=False)
        tick = tk.Checkbutton(row, text=t("collage.clip_names"), variable=self.on)
        tick.pack(side="left")
        add_tooltip(tick, t("collage.clip_names_tip"))

    def script(self, clips: list[Slot], placed: list[grid.Placed], canvas: grid.Canvas) -> str:
        """The names' subtitle file for the collage ("" when they're off)."""
        if not self.on.get():
            return ""
        from core.paths import temp_dir

        names = {i: s.shown_name for i, s in enumerate(clips)}
        path = os.path.join(temp_dir("collage_names_"), "names.ass")
        return grid.names_script(placed, names, canvas).write(path)
