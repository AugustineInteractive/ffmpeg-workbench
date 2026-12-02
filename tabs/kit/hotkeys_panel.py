"""
tabs/kit/hotkeys_panel.py - Settings > Hotkeys: every action, where it works
and its keys (a main one and an alternative), changed by pressing the new key.

A key already doing something where the action works is offered back: use
it here (the other action loses it) or keep things as they are.  A tool's
own key may repeat another tool's, or take over a tool-wide key on that
tool - only keys that would fire together count as a clash.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from core import hotkeys as hk
from core.i18n import t_or
from core.scaling import px
from tabs.kit.hotkey_names import name_of, scope_name
from tabs.kit.tktyped import grab_when_shown, linked_scrollbar

_COLUMNS = ("key", "alt")


class HotkeysPanel(ttk.Frame):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        tk.Label(
            self,
            text=t_or(
                "hotkeys.intro",
                "Double-click a key to change it, then press the new key (with Ctrl, Alt or Shift "
                "if you like).  A tool's own keys only work while that tool is open, so they may "
                "repeat another tool's.",
            ),
            justify="left",
            anchor="w",
            wraplength=px(820),
        ).pack(fill="x", padx=px(10), pady=px(8, 4))
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=px(10), pady=px(2))
        tk.Label(bar, text=t_or("hotkeys.search", "Search:")).pack(side="left")
        self.search_var = tk.StringVar()
        search = tk.Entry(bar, textvariable=self.search_var, width=28)
        search.pack(side="left", padx=px(4))
        self.search_var.trace_add("write", self._searched)
        for text, cmd in (
            (t_or("hotkeys.change", "Change key…"), lambda: self.change(0)),
            (t_or("hotkeys.change_alt", "Change alternative…"), lambda: self.change(1)),
            (t_or("hotkeys.clear", "Clear"), self.clear),
            (t_or("hotkeys.reset_one", "Default for this"), self.reset_one),
            (t_or("hotkeys.reset_all", "All defaults"), self.reset_all),
        ):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=px(2))
        body = tk.Frame(self)
        body.pack(fill="both", expand=True, padx=px(10), pady=px(6))
        self.tree = ttk.Treeview(body, columns=_COLUMNS, height=18, selectmode="browse")
        self.tree.heading("#0", text=t_or("hotkeys.action", "Action"), anchor="w")
        self.tree.heading("key", text=t_or("hotkeys.key", "Key"), anchor="w")
        self.tree.heading("alt", text=t_or("hotkeys.alt", "Alternative"), anchor="w")
        self.tree.column("#0", width=px(430), stretch=True)
        self.tree.column("key", width=px(150), stretch=False)
        self.tree.column("alt", width=px(150), stretch=False)
        bar_y = linked_scrollbar(body, self.tree)
        bar_y.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-Button-1>", self._double)
        self.fill()

    def _groups(self) -> list[tuple[str, list[str]]]:
        everywhere = [a.id for a in hk.in_scope(hk.GLOBAL)]
        groups = [
            (scope_name(hk.GLOBAL), [a for a in everywhere if not a.startswith("go.")]),
            (scope_name("go"), [a for a in everywhere if a.startswith("go.")]),
            (scope_name(hk.TOOLS), [a.id for a in hk.in_scope(hk.TOOLS)]),
        ]
        groups += [(scope_name(s), [a.id for a in hk.in_scope(s)]) for s in hk.tool_scopes()]
        return groups

    def fill(self) -> None:
        """(Re)list every action that matches the search."""
        chosen = self.selected()
        self.tree.delete(*self.tree.get_children())
        query = self.search_var.get().strip().lower()
        for title, actions in self._groups():
            rows = [(a, name_of(a), hk.slot(a, 0), hk.slot(a, 1)) for a in actions]
            if query:
                rows = [r for r in rows if query in f"{title} {r[1]} {r[2]} {r[3]}".lower()]
            if not rows:
                continue
            group = self.tree.insert("", "end", text=title, open=True)
            for aid, name, key, alt in rows:
                self.tree.insert(group, "end", iid=aid, text=name, values=(key, alt))
        if chosen and self.tree.exists(chosen):
            self.tree.selection_set(chosen)
            self.tree.see(chosen)

    def _searched(self, *_: object) -> None:
        self.fill()

    def selected(self) -> str:
        sel = self.tree.selection()
        return sel[0] if sel and sel[0] in hk.BY_ID else ""

    def _double(self, event: tk.Event[tk.Misc]) -> None:
        column = self.tree.identify_column(event.x)
        self.change(1 if column == "#2" else 0)

    # ── changing ─────────────────────────────────────────────────────────────

    def change(self, slot: int) -> None:
        aid = self.selected()
        if not aid:
            return
        key = KeyCatcher(self, name_of(aid)).result
        if key is None:
            return
        self.set_key(aid, slot, key)

    def set_key(self, aid: str, slot: int, key: str) -> bool:
        """Give *aid* the *key*, asking first when it is already in use there."""
        taken = hk.clashes(aid, key) if key else []
        if taken:
            others = "\n".join(
                f"  • {name_of(o)}  ({scope_name(hk.BY_ID[o].scope)})" for o in taken
            )
            if not messagebox.askyesno(
                t_or("hotkeys.in_use_title", "Key already used"),
                t_or(
                    "hotkeys.in_use",
                    '{key} already does this:\n{others}\n\nUse it for "{action}" instead?',
                ).format(key=key, others=others, action=name_of(aid)),
                parent=self,
            ):
                return False
        hk.assign(aid, slot, key)
        self.fill()
        return True

    def clear(self) -> None:
        aid = self.selected()
        if aid:
            for slot in range(hk.SLOTS):
                hk.assign(aid, slot, "")
            self.fill()

    def reset_one(self) -> None:
        aid = self.selected()
        if aid:
            hk.reset(aid)
            self.fill()

    def reset_all(self) -> None:
        if messagebox.askyesno(
            t_or("hotkeys.reset_all", "All defaults"),
            t_or("hotkeys.reset_all_ask", "Put every key back as it came?"),
            parent=self,
        ):
            hk.reset()
            self.fill()


class KeyCatcher(tk.Toplevel):
    """A small window that waits for a key press: *result* is the key
    ("Ctrl+Shift+S"), "" to remove it, or None when cancelled."""

    def __init__(self, parent: tk.Misc, action: str, *, wait: bool = True) -> None:
        super().__init__(parent)
        self.title(t_or("hotkeys.press_title", "Press a key"))
        self.transient(parent.winfo_toplevel())  # type: ignore[arg-type]
        self.resizable(False, False)
        self.result: str | None = None
        self._key = ""
        tk.Label(self, text=action, font=("TkDefaultFont", 11, "bold")).pack(
            padx=px(16), pady=px(12, 4)
        )
        tk.Label(
            self,
            text=t_or(
                "hotkeys.press",
                "Press the new key or combination now.\n(Esc counts too - use the buttons to finish.)",
            ),
            justify="center",
        ).pack(padx=px(16))
        self.shown = tk.Label(self, text="…", font=("TkDefaultFont", 16, "bold"), width=18)
        self.shown.pack(padx=px(16), pady=px(10))
        row = tk.Frame(self)
        row.pack(pady=px(0, 12))
        self.use_btn = ttk.Button(
            row, text=t_or("hotkeys.use", "Use it"), command=self._use, state="disabled"
        )
        self.use_btn.pack(side="left", padx=px(4))
        ttk.Button(row, text=t_or("hotkeys.none", "No key"), command=self._none).pack(
            side="left", padx=px(4)
        )
        ttk.Button(row, text=t_or("hotkeys.cancel", "Cancel"), command=self.destroy).pack(
            side="left", padx=px(4)
        )
        self.bind("<KeyPress>", self.pressed)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.focus_force()
        if wait:
            grab_when_shown(self)
            self.wait_window()

    def pressed(self, event: tk.Event[tk.Misc]) -> str:
        key = hk.from_event(str(event.keysym), int(event.state))
        if key:
            self._key = key
            self.shown.config(text=key)
            self.use_btn.config(state="normal")
        return "break"  # Tab, Space and Enter are keys here, not focus moves or presses

    def _use(self) -> None:
        self.result = self._key
        self.destroy()

    def _none(self) -> None:
        self.result = ""
        self.destroy()
