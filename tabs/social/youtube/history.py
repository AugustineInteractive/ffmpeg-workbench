"""Video Downloader: the download history (kept between sessions) and its list."""

from __future__ import annotations

import json
import os
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk
from typing import Any

from core.i18n import t, t_or
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.tktyped import linked_scrollbar
from tabs.social.youtube.shared import history_file


def load_history() -> list[dict[str, Any]]:
    try:
        if os.path.isfile(history_file()):
            with open(history_file(), encoding="utf-8") as f:
                return list(json.load(f))
    except (OSError, ValueError):
        pass
    return []


class History:
    """The "Download history" bar (show/hide, clear) and the list under it; a
    double click opens a download's folder."""

    def __init__(self, root: tk.Misc) -> None:
        self.entries = load_history()
        self.visible = True
        self._build_bar(root)
        self.body = tk.Frame(root, bg=CLR["bg"])
        self.body.pack(fill="x")
        self._build_list()
        self.refresh()

    def _build_bar(self, root: tk.Misc) -> None:
        bar = tk.Frame(root, bg=CLR["panel"])
        bar.pack(fill="x", padx=px(20), pady=px(8, 0))
        self.toggle_btn = tk.Button(
            bar,
            text=t("youtube.download_history"),
            font=(UI_FONT, 9, "bold"),
            relief="flat",
            cursor="hand2",
            bg=CLR["panel"],
            fg=CLR["fg"],
            activebackground=CLR["panel"],
            activeforeground=CLR["accent"],
            command=self.toggle,
            anchor="w",
        )
        self.toggle_btn.pack(side="left", fill="x", expand=True, padx=px(4), pady=px(4))
        tk.Button(
            bar,
            text=t("youtube.clear_history"),
            relief="flat",
            font=(UI_FONT, 8),
            cursor="hand2",
            bg=CLR["panel"],
            fg=CLR["fgdim"],
            activebackground=CLR["red"],
            activeforeground="white",
            command=self.clear,
        ).pack(side="right", padx=px(6))

    def _build_list(self) -> None:
        cols = ("date", "title", "duration", "file")
        self.tree = ttk.Treeview(self.body, columns=cols, show="headings", height=5)
        for col, text, width in (
            ("date", t_or("youtube.col_date", "Date"), 130),
            ("title", t_or("youtube.col_title", "Title"), 260),
            ("duration", t_or("youtube.col_duration", "Duration"), 80),
            ("file", t_or("youtube.col_file", "File"), 220),
        ):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=px(width))
        sb = linked_scrollbar(self.body, self.tree)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self._open_picked)

    def add(self, title: str, duration: str, url: str, file_path: str) -> None:
        """A finished download, saved at once (call on the Tk thread)."""
        self.entries.append(
            {
                "ts": datetime.now().isoformat(timespec="seconds"),
                "title": title,
                "duration": duration,
                "url": url,
                "file": file_path,
            }
        )
        self._save()
        self.tree.after(0, self.refresh)

    def _save(self) -> None:
        try:
            with open(history_file(), "w", encoding="utf-8") as f:
                json.dump(self.entries, f, indent=2, ensure_ascii=False)
        except (OSError, ValueError):
            pass

    def toggle(self) -> None:
        self.visible = not self.visible
        if self.visible:
            self.body.pack(fill="x")
            self.toggle_btn.config(text=t("youtube.download_history"))
        else:
            self.body.pack_forget()
            self.toggle_btn.config(text="▶  " + t("tab.youtube_downloader"))

    def refresh(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        for entry in reversed(self.entries[-200:]):
            ts = entry.get("ts", "")
            title = entry.get("title", "")
            dur = entry.get("duration", "")
            fpath = entry.get("file", "")
            self.tree.insert("", tk.END, values=(ts, title[:50], dur, fpath), tags=("entry",))

    def _open_picked(self, _event: object) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        vals = self.tree.item(sel[0], "values")
        fpath = vals[3] if vals and len(vals) > 3 else ""
        if not fpath:
            return
        from core.hardware import open_in_explorer, reveal_file

        if os.path.isfile(fpath):
            reveal_file(fpath)
        elif os.path.isdir(fpath):
            open_in_explorer(fpath)

    def clear(self) -> None:
        if messagebox.askyesno(t("msg.clear_history_title"), t("msg.delete_all_history")):
            self.entries = []
            self._save()
            self.refresh()
