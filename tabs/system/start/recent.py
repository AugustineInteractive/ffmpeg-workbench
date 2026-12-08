"""Start page: the recently used tools and files, beside the file area (or a
welcome for someone new)."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable, Sequence

from core import catalog, i18n, tools
from core import settings as _settings
from core.scaling import px
from core.tools import Key, ToolId
from tabs.base_tab import CLR, UI_FONT
from tabs.kit import labels


def show_recent(
    frame: tk.Frame,
    used: Sequence[Key],
    go: Callable[[ToolId], object],
    load_file: Callable[[str], object],
) -> None:
    """*frame* emptied and filled: up to four of the tools *used* (most recent
    first; *go* opens one) and three recent files (*load_file* takes one)."""
    for w in frame.winfo_children():
        w.destroy()
    # the app's tools (a custom tab opened lately has no card here)
    recent = [t for t in used if isinstance(t, ToolId) and tools.spec(t).name in catalog.TOOLS][:4]
    files = [p for p in _settings.RECENT_FILES.get() if os.path.isfile(p)][:3]
    if not recent and not files:
        tk.Label(
            frame,
            text=i18n.t("start.new_here"),
            font=(UI_FONT, 10, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(anchor="w")
        for line in (
            "Pick a goal below, or type what you",
            "want in the search box. Nothing is",
            "uploaded - your files stay yours.",
        ):
            tk.Label(frame, text=line, font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fgdim"]).pack(
                anchor="w"
            )
        return
    if recent:
        tk.Label(
            frame,
            text=i18n.t("start.recently_used"),
            font=(UI_FONT, 10, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(anchor="w")
        for tid in recent:
            spec = tools.spec(tid)
            lbl = tk.Label(
                frame,
                text=f"{spec.icon or '•'}  {labels.tool(tid)}",
                font=(UI_FONT, 10),
                bg=CLR["bg"],
                fg=CLR["accent"],
                cursor="hand2",
            )
            lbl.pack(anchor="w", pady=px(1))
            lbl.bind("<Button-1>", lambda _e, k=tid: go(k))
    if files:
        tk.Label(
            frame,
            text=i18n.t("start.recent_files"),
            font=(UI_FONT, 10, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(anchor="w", pady=px(8 if recent else 0, 0))
        for p in files:
            name = os.path.basename(p)
            lbl = tk.Label(
                frame,
                text="📄  " + (name if len(name) <= 34 else name[:31] + "…"),
                font=(UI_FONT, 10),
                bg=CLR["bg"],
                fg=CLR["accent"],
                cursor="hand2",
            )
            lbl.pack(anchor="w", pady=px(1))
            lbl.bind("<Button-1>", lambda _e, f=p: load_file(f))
