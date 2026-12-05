"""Webcam Studio: the recording timer's row under Record - a countdown before
recording starts, and a length after which it stops by itself
(core/webcam/timer.py)."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core.i18n import t
from core.scaling import px
from core.webcam import timer
from tabs.base_tab import CLR, UI_FONT, add_tooltip


class RecordTimer:
    """The row under Record, built into *parent*: count down [3] s, stop after [1:30]."""

    def __init__(self, parent: tk.Misc) -> None:
        row = tk.Frame(parent)
        row.pack(anchor="w", pady=px(2))
        tk.Label(row, text=t("webcam.count_down"), font=(UI_FONT, 9)).pack(side="left")
        self.countdown_var = tk.StringVar(value="0")
        ttk.Combobox(
            row,
            textvariable=self.countdown_var,
            values=[str(s) for s in timer.COUNTDOWNS],
            width=3,
        ).pack(side="left", padx=px(4, 2))
        tk.Label(row, text="s", font=(UI_FONT, 9), fg=CLR["fgdim"]).pack(side="left")
        tk.Label(row, text=t("webcam.stop_after"), font=(UI_FONT, 9)).pack(
            side="left", padx=px(12, 0)
        )
        self.limit_var = tk.StringVar(value="")
        limit = tk.Entry(row, textvariable=self.limit_var, width=7)
        limit.pack(side="left", padx=px(4, 0))
        add_tooltip(limit, t("webcam.stop_after_tip"))

    def value(self) -> timer.Timer:
        """The countdown and the limit.  ValueError (a sentence) when either
        can't be read."""
        text = self.countdown_var.get().strip() or "0"
        if not text.isdigit() or int(text) > 60:
            raise ValueError(t("webcam.countdown_is_whole_seconds"))
        return timer.Timer(int(text), timer.parse_limit(self.limit_var.get()))
