"""What every part of the Settings uses: helpers and constants."""

from __future__ import annotations

import tkinter as tk
from typing import Any

from core.scaling import px
from tabs.base_tab import CLR, UI_FONT

FormVar = tk.StringVar | tk.BooleanVar  # a network setting: text, or a tick box


def set_form(var: FormVar, value: object) -> None:
    """Put a setting's *value* in its form variable (a tick box takes a bool)."""
    if isinstance(var, tk.BooleanVar):
        var.set(bool(value))
    else:
        var.set(str(value))


class NetForm:
    """What every section of the Network tab builds with: the scrolling body,
    the saved settings, one Tk variable per setting (kept in *variables*)."""

    def __init__(self, body: tk.Frame, cfg: dict[str, Any], variables: dict[str, FormVar]) -> None:
        self.body, self.cfg, self.variables = body, cfg, variables

    def var(self, key: str) -> FormVar:
        from core import network as _net

        default = _net.DEFAULTS[key]
        v: FormVar = (
            tk.BooleanVar(value=bool(self.cfg.get(key, default)))
            if isinstance(default, bool)
            else tk.StringVar(value=str(self.cfg.get(key, default) or ""))
        )
        self.variables[key] = v
        return v

    def text_var(self, key: str) -> tk.StringVar:
        v = self.var(key)
        assert isinstance(v, tk.StringVar), key
        return v

    def section(self, title: str) -> tk.LabelFrame:
        lf = tk.LabelFrame(self.body, text=f"  {title}  ", padx=px(12), pady=px(8))
        lf.pack(fill="x", padx=px(20), pady=px(6))
        return lf

    def hint(self, parent: tk.Misc, text: str) -> None:
        tk.Label(
            parent,
            text=text,
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
            justify="left",
            anchor="w",
            wraplength=px(760),
        ).pack(anchor="w", fill="x")
