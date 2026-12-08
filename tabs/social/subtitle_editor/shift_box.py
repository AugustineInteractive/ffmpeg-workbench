"""Subtitle Editor: move the chosen lines, those from the chosen one on, or all
of them, earlier or later (subtitles out of step with the speech)."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from core.i18n import Labels, t
from core.ops import subedit as se
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, form_row

SCOPES = Labels(
    "subtitle_editor.scope",
    {
        "selected": "The chosen lines",
        "from_here": "From the chosen line to the end",
        "all": "Every line",
    },
)


class ShiftBox:
    """*on_shift(by_ms, scope)* moves the lines (scope: one of :data:`SCOPES`)."""

    def __init__(self, parent: tk.Misc, on_shift: Callable[[int, str], object]) -> None:
        self.box = tk.LabelFrame(
            parent, text=t("subtitle_editor.move_lines"), padx=px(10), pady=px(6)
        )
        self._on_shift = on_shift
        self.amount_var = tk.StringVar(value="0.5")
        amount = tk.Entry(self.box, textvariable=self.amount_var, width=8)
        seconds = tk.Label(self.box, text=t("subtitle_editor.seconds"))
        earlier = tk.Button(
            self.box,
            text=t("subtitle_editor.earlier"),
            relief="flat",
            cursor="hand2",
            command=lambda: self._go(-1),
        )
        later = tk.Button(
            self.box,
            text=t("subtitle_editor.later"),
            relief="flat",
            cursor="hand2",
            command=lambda: self._go(1),
        )
        form_row(self.box, 0, t("subtitle_editor.move_by"), amount, seconds, earlier, later)
        self.scope_var = tk.StringVar(value="selected")
        which = tk.Frame(self.box)
        for scope, label in SCOPES.items():
            tk.Radiobutton(
                which,
                text=label,
                variable=self.scope_var,
                value=scope,
            ).pack(anchor="w")
        form_row(self.box, 1, t("subtitle_editor.which_lines"), which)
        tk.Label(
            self.box,
            text=t("subtitle_editor.move_hint"),
            fg=CLR["fgdim"],
            justify="left",
            wraplength=px(440),
        ).grid(row=2, column=0, columnspan=2, sticky="w")

    def amount(self) -> int:
        """How far to move, in ms (ValueError with a sentence for a bad number)."""
        limit = se.MAX_SHIFT / 1000
        seconds = common.number(
            self.amount_var.get().strip() or "0", t("subtitle_editor.move_by"), 0, limit
        )
        return round(seconds * 1000)

    def _go(self, sign: int) -> None:
        try:
            by = self.amount()
        except ValueError as exc:
            from tkinter import messagebox

            messagebox.showwarning(t("common.warning"), str(exc), parent=self.box)
            return
        self._on_shift(sign * by, self.scope_var.get())
