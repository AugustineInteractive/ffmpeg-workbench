"""WebM Maker: the Advanced tab's right column, below the resolution - the trim
and the extra options (frame rate, pixel format, metadata, looping, VP9's tiles
and row threading)."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from core.i18n import t, t_or
from core.scaling import px
from tabs.base_tab import CLR
from tabs.kit.time_fields import RangePicker
from tabs.kit.widgets import ChoiceBox
from tabs.social.webm_maker.advanced import section
from tabs.social.webm_maker.shared import PIX_FORMATS, PixFmt


def trim_box(right: tk.Misc, source: Callable[[], str]) -> RangePicker:
    """The Advanced tab's trim (empty end: to the end)."""
    box = section(right, "webm_maker.trim_section", pady=8)
    row = tk.Frame(box)
    row.pack(fill="x")
    tk.Label(row, text=t("muter.from")).pack(side="left")
    trim = RangePicker(
        row, end_hint=t_or("hint.empty_to_the_end", "(empty = to the end)"), source=source
    )
    trim.pack(side="left", padx=px(4))
    return trim


class ExtrasBox:
    """*tooltip(widget, text)* is the page's.  VP9's own row hides for VP8."""

    def __init__(self, right: tk.Misc, tooltip: Callable[[tk.Misc, str], object]) -> None:
        box = section(right, "webm_maker.extra_options_section", pady=8)
        ex1 = tk.Frame(box)
        ex1.pack(fill="x", pady=px(2))
        tk.Label(ex1, text=t("webm_maker.fps_label")).pack(side="left")
        self.fps = tk.StringVar(value="0")
        ttk.Combobox(
            ex1,
            textvariable=self.fps,
            values=["0", "24", "25", "30", "50", "60"],
            width=6,
            state="normal",
        ).pack(side="left", padx=px(4))
        tk.Label(ex1, text=t("webm_maker.pixel_format")).pack(side="left", padx=px(12, 0))
        # "Source" is relabelled with the detected format once a file loads
        self.pixfmt = ChoiceBox(ex1, PIX_FORMATS, PixFmt.SOURCE, width=22)
        self.pixfmt.pack(side="left", padx=px(4))
        ex2 = tk.Frame(box)
        ex2.pack(fill="x", pady=px(2))
        self.strip_meta = tk.BooleanVar(value=True)
        tk.Checkbutton(
            ex2, text=t("webm_maker.strip_metadata_checkbox"), variable=self.strip_meta
        ).pack(side="left")
        self.loop = tk.BooleanVar(value=False)
        tk.Checkbutton(ex2, text=t("webm_maker.loop_flag_checkbox"), variable=self.loop).pack(
            side="left", padx=px(20)
        )
        self.vp9_row = tk.Frame(box)
        self.vp9_row.pack(fill="x", pady=px(2))
        self._build_vp9(tooltip)

    def _build_vp9(self, tooltip: Callable[[tk.Misc, str], object]) -> None:
        """Tile columns and row threading (VP9 only)."""
        row = self.vp9_row
        tile_lbl = tk.Label(row, text=t("webm_maker.tile_columns_vp9"))
        tile_lbl.pack(side="left")
        self.tile_cols = tk.StringVar(value="2")
        tile_cb = ttk.Combobox(
            row,
            textvariable=self.tile_cols,
            values=["0", "1", "2", "3", "4", "6"],
            state="readonly",
            width=4,
        )
        tile_cb.pack(side="left", padx=px(4))
        tooltip(tile_lbl, t("webm_maker.tile_columns_tooltip"))
        tooltip(tile_cb, t("webm_maker.tile_columns_tooltip"))
        rowmt_lbl = tk.Label(row, text=t("webm_maker.row_mt"), fg=CLR["fgdim"])
        rowmt_lbl.pack(side="left", padx=px(10, 0))
        self.row_mt = tk.BooleanVar(value=True)
        rowmt_cb = tk.Checkbutton(row, variable=self.row_mt)
        rowmt_cb.pack(side="left")
        tooltip(rowmt_lbl, t("webm_maker.row_mt_tooltip"))
        tooltip(rowmt_cb, t("webm_maker.row_mt_tooltip"))

    def follow_codec(self, codec: str) -> None:
        if codec == "VP9":
            self.vp9_row.pack(fill="x", pady=px(2))
        else:
            self.vp9_row.pack_forget()

    def show_source_pixfmt(self, pixfmt: str) -> None:
        """The first choice names the source's own pixel format, once known."""
        self.pixfmt.relabel(
            PixFmt.SOURCE, f"Source ({pixfmt})" if pixfmt else PIX_FORMATS[PixFmt.SOURCE]
        )
