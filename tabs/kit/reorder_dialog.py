"""
tabs/kit/reorder_dialog.py - "Reorder drop-down menu?": put a drop-down's
choices in your own order.

The choices are listed as they show; drag them, or use Move to top / Move up /
Move down (Ctrl+Home, Ctrl+Up, Ctrl+Down).  "Reset to the original order"
puts back the tool's own order; Save keeps it (what is kept, and how, is
core/dropdown_order.py; the ⇅ that opens this is tabs/kit/reorder.py).
"""

from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable, Sequence

from core.i18n import t
from core.scaling import px
from tabs.kit.tktyped import linked_scrollbar, make_transient, nearest_row, row_text, selected_rows


class ReorderDialog:
    """The window; *on_save* gets the choices in the order the person left them."""

    def __init__(
        self,
        parent: tk.Misc,
        shown: Sequence[str],
        original: Sequence[str],
        on_save: Callable[[list[str]], object],
        current: str = "",
    ) -> None:
        self.original = list(original)
        self.on_save = on_save
        self._drag: int | None = None
        self.win = tk.Toplevel(parent)
        self.win.withdraw()
        self.win.title(t("reorder.title"))
        body = tk.Frame(self.win, padx=px(14), pady=px(12))
        body.pack(fill="both", expand=True)
        tk.Label(body, text=t("reorder.hint"), justify="left", anchor="w", wraplength=px(420)).pack(
            fill="x", pady=px(0, 8)
        )
        self.list = self._make_list(body, shown)
        self._make_buttons(body)
        self.fill(shown, current)
        self.win.bind("<Escape>", lambda _e: self.cancel())
        self.win.bind("<Return>", lambda _e: self.save())
        self.win.protocol("WM_DELETE_WINDOW", self.cancel)
        make_transient(self.win, parent.winfo_toplevel())
        self.win.deiconify()
        self.list.focus_set()

    # ── building ─────────────────────────────────────────────────────────────

    def _make_list(self, body: tk.Frame, shown: Sequence[str]) -> tk.Listbox:
        row = tk.Frame(body)
        row.pack(fill="both", expand=True)
        widest = max((len(s) for s in shown), default=20)
        box = tk.Listbox(
            row, height=min(14, max(6, len(shown))), width=min(60, max(30, widest + 2)),
            exportselection=False, activestyle="dotbox",
        )  # fmt: skip
        box.pack(side="left", fill="both", expand=True)
        if len(shown) > 14:
            linked_scrollbar(row, box).pack(side="left", fill="y")
        side = tk.Frame(row)
        side.pack(side="left", fill="y", padx=px(10, 0))
        for key, fn in (
            ("reorder.to_top", self.to_top),
            ("reorder.up", lambda: self.move(-1)),
            ("reorder.down", lambda: self.move(1)),
        ):
            tk.Button(side, text=t(key), command=fn, width=14).pack(fill="x", pady=px(2))
        box.bind("<ButtonPress-1>", self._grab, add=True)
        box.bind("<B1-Motion>", self._dragged, add=True)
        box.bind("<ButtonRelease-1>", lambda _e: self._drop())
        box.bind("<Control-Up>", lambda _e: self._key(-1))
        box.bind("<Control-Down>", lambda _e: self._key(1))
        box.bind("<Control-Home>", lambda _e: self._key(0))
        return box

    def _make_buttons(self, body: tk.Frame) -> None:
        bar = tk.Frame(body)
        bar.pack(fill="x", pady=px(12, 0))
        tk.Button(bar, text=t("reorder.reset"), command=self.reset).pack(side="left")
        tk.Button(bar, text=t("reorder.save"), command=self.save, width=10).pack(
            side="right", padx=px(6, 0)
        )
        tk.Button(bar, text=t("reorder.cancel"), command=self.cancel, width=10).pack(side="right")

    # ── the list ─────────────────────────────────────────────────────────────

    def fill(self, items: Sequence[str], select: str = "") -> None:
        self.list.delete(0, "end")
        for item in items:
            self.list.insert("end", item)
        at = list(items).index(select) if select in items else 0
        self._select(at)

    def items(self) -> list[str]:
        return [row_text(self.list, i) for i in range(self.list.size())]

    def chosen(self) -> int | None:
        sel = selected_rows(self.list)
        return sel[0] if sel else None

    def _select(self, i: int) -> None:
        if not self.list.size():
            return
        self.list.selection_clear(0, "end")
        self.list.selection_set(i)
        self.list.activate(i)
        self.list.see(i)

    def _put(self, i: int, to: int) -> None:
        """Move the entry at *i* to *to*."""
        items = self.items()
        if not (0 <= i < len(items) and 0 <= to < len(items)) or i == to:
            return
        items.insert(to, items.pop(i))
        self.fill(items)
        self._select(to)

    def move(self, step: int) -> None:
        i = self.chosen()
        if i is not None:
            self._put(i, i + step)

    def to_top(self) -> None:
        i = self.chosen()
        if i is not None:
            self._put(i, 0)

    def _key(self, step: int) -> str:
        """Ctrl+Up / Ctrl+Down (*step* ±1), Ctrl+Home (0)."""
        if step:
            self.move(step)
        else:
            self.to_top()
        return "break"

    def reset(self) -> None:
        """The tool's own order back in the list (kept when Save is pressed)."""
        i = self.chosen()
        current = self.items()[i] if i is not None else ""
        self.fill(self.original, current)

    # ── dragging ─────────────────────────────────────────────────────────────

    def _grab(self, e: tk.Event[tk.Listbox]) -> None:
        self._drag = nearest_row(self.list, e.y) if self.list.size() else None

    def _dragged(self, e: tk.Event[tk.Listbox]) -> str | None:
        if self._drag is None:
            return None
        to = nearest_row(self.list, e.y)
        if to != self._drag:
            self._put(self._drag, to)
            self._drag = to
        return "break"  # the list's own drag would select as it goes

    def _drop(self) -> None:
        self._drag = None

    # ── closing ──────────────────────────────────────────────────────────────

    def save(self) -> None:
        items = self.items()
        self.close()
        self.on_save(items)

    def cancel(self) -> None:
        self.close()

    def close(self) -> None:
        with contextlib.suppress(tk.TclError):
            self.win.destroy()
