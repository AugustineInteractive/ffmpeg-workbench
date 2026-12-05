"""
tabs/kit/keyframes.py - the "Move it with keyframes" box shared by Image
Watermark, Picture-in-Picture and the text Watermarker (core/keyframes.py
turns the keys into FFmpeg or libass motion).

A table of keyframes (time, where, how big, turned, see-through); the boxes
under it edit the chosen one; "+ Add here" adds one at the preview's moment,
starting from wherever the motion has it at that time.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import NamedTuple

from core import keyframes as kf
from core.i18n import Labels, t_or
from core.scaling import px

EASE_LABELS = Labels(
    "keyframes.eases", {"smooth": "Smooth (ease in and out)", "linear": "Even speed"}
)


class NumberField(NamedTuple):
    """One row of _FIELDS: the attribute it sets, its label, lowest, highest."""

    attr: str
    label: str
    lo: float
    hi: float


_FIELDS = (  # (attribute, label, from, to)
    NumberField("t", "Time (s):", 0.0, 36000.0),
    NumberField("x", t_or("keyframes.across", "Across (%):"), -50.0, 150.0),
    NumberField("y", t_or("keyframes.down", "Down (%):"), -50.0, 150.0),
    NumberField("scale", t_or("keyframes.size", "Size (%):"), 1.0, 1000.0),
    NumberField("angle", t_or("keyframes.turn", "Turn (°):"), -3600.0, 3600.0),
    NumberField("opacity", t_or("keyframes.opacity", "Opacity (%):"), 0.0, 100.0),
)


class KeyframePanel(tk.LabelFrame):
    """*here()*: the time the page's preview shows; *start()*: where the overlay
    is without keyframes (a Key at 0 s), so the first keys begin from it;
    *on_change()* after every edit."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        here: Callable[[], float],
        start: Callable[[], kf.Key],
        on_change: Callable[[], object],
    ) -> None:
        super().__init__(parent, text=f"  {t_or('keyframes.title', 'Move it with keyframes')}  ")
        self._here, self._start, self._on_change = here, start, on_change
        self.on_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            self,
            text=t_or("keyframes.use", "Animate where it is, its size, turn and opacity over time"),
            variable=self.on_var,
            command=self._toggled,
        ).pack(anchor="w")
        self.body = tk.Frame(self)
        self.key_list: list[kf.Key] = []
        self._build_table()
        self._build_fields()

    # ── building ─────────────────────────────────────────────────────────────

    def _build_table(self) -> None:
        cols = [a for a, *_ in _FIELDS]
        self.table = ttk.Treeview(self.body, columns=cols, show="headings", height=5)
        for attr, label, *_ in _FIELDS:
            self.table.heading(attr, text=t_or(f"keyframes.{attr}", label).rstrip(":"))
            self.table.column(attr, width=px(80), anchor="center")
        self.table.pack(fill="x", pady=px(2))
        self.table.bind("<<TreeviewSelect>>", lambda _e: self._selected())
        bar = tk.Frame(self.body)
        bar.pack(fill="x", pady=px(2))
        tk.Button(
            bar, text=t_or("keyframes.add_here", "+ Add here"), relief="flat", command=self.add_here
        ).pack(side="left")
        tk.Button(
            bar, text=t_or("keyframes.remove", "Remove"), relief="flat", command=self.remove
        ).pack(side="left", padx=px(4))
        tk.Label(bar, text=t_or("keyframes.motion", "Motion:")).pack(side="left", padx=px(12, 4))
        self.ease_var = tk.StringVar(value=EASE_LABELS["smooth"])
        box = ttk.Combobox(
            bar,
            textvariable=self.ease_var,
            values=list(EASE_LABELS.values()),
            state="readonly",
            width=24,
        )
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>", lambda _e: self._on_change())

    def _build_fields(self) -> None:
        row = tk.Frame(self.body)
        row.pack(fill="x", pady=px(2))
        self.vars: dict[str, tk.StringVar] = {}
        for i, (attr, label, *_r) in enumerate(_FIELDS):
            tk.Label(row, text=t_or(f"keyframes.{attr}", label)).grid(
                row=i // 3, column=(i % 3) * 2, sticky="e", padx=px(2)
            )
            var = tk.StringVar()
            self.vars[attr] = var
            entry = tk.Entry(row, textvariable=var, width=8)
            entry.grid(row=i // 3, column=(i % 3) * 2 + 1, sticky="w", padx=px(2, 10))
            entry.bind("<Return>", lambda _e: self.apply())
            entry.bind("<FocusOut>", lambda _e: self.apply())

    # ── behaviour ────────────────────────────────────────────────────────────

    @property
    def active(self) -> bool:
        return bool(self.on_var.get()) and len(self.key_list) > 0

    @property
    def ease(self) -> str:
        return EASE_LABELS.code_of(self.ease_var.get(), "smooth")

    def _toggled(self) -> None:
        if self.on_var.get():
            self.body.pack(fill="x")
            if not self.key_list:  # start from where the overlay is now
                self.key_list = [self._start()]
                self._fill(select=0)
        else:
            self.body.pack_forget()
        self._on_change()

    def _fill(self, select: int | None = None) -> None:
        self.key_list = kf.ordered(self.key_list)
        self.table.delete(*self.table.get_children())
        for i, k in enumerate(self.key_list):
            self.table.insert(
                "",
                "end",
                iid=str(i),
                values=(
                    f"{k.t:g}",
                    f"{k.x:g}",
                    f"{k.y:g}",
                    f"{k.scale:g}",
                    f"{k.angle:g}",
                    f"{round(k.opacity * 100):g}",
                ),
            )
        if select is not None and self.key_list:
            i = max(0, min(select, len(self.key_list) - 1))
            self.table.selection_set(str(i))

    def _index(self) -> int | None:
        sel = self.table.selection()
        return int(sel[0]) if sel else None

    def _selected(self) -> None:
        i = self._index()
        if i is None:
            return
        k = self.key_list[i]
        for attr, var in self.vars.items():
            v = getattr(k, attr) * (100 if attr == "opacity" else 1)
            var.set(f"{v:g}")

    def add_here(self, at: float | None = None) -> kf.Key:
        """A key at *at* (the preview's time), where the motion has it then."""
        at = self._here() if at is None else at
        if self.key_list:
            vals = {a: kf.value_at(self.key_list, a, at, self.ease) for a in kf.ATTRS}
            key = kf.Key(at, **vals)
        else:
            key = kf.Key(at, **{a: getattr(self._start(), a) for a in kf.ATTRS})
        self.key_list = [k for k in self.key_list if abs(k.t - at) > 1e-3] + [key]
        self._fill(select=kf.ordered(self.key_list).index(key) if key in self.key_list else None)
        self._selected()
        self._on_change()
        return key

    def remove(self) -> None:
        i = self._index()
        if i is None or len(self.key_list) <= 1:
            return
        del self.key_list[i]
        self._fill(select=i)
        self._on_change()

    def apply(self) -> None:
        """The boxes' values into the chosen key."""
        i = self._index()
        if i is None:
            return
        vals: dict[str, float] = {}
        for attr, _label, lo, hi in _FIELDS:
            try:
                v = float(self.vars[attr].get().replace(",", "."))
            except ValueError:
                return
            v = min(max(v, lo), hi)
            vals[attr] = v / 100 if attr == "opacity" else v
        new = kf.Key(**vals)
        self.key_list[i] = new
        self._fill(select=kf.ordered(self.key_list).index(new))
        self._on_change()

    def set_keys(self, keys: list[kf.Key], *, notify: bool = True) -> None:
        """Replace every key (and switch keyframes on); *notify*: tell the page."""
        self.key_list = kf.ordered(keys)
        self.on_var.set(True)
        self.body.pack(fill="x")
        self._fill(select=0)
        if notify:
            self._on_change()
