"""Video Downloader: the download history (kept between sessions) and its list."""

from __future__ import annotations

import json
import os
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from core.i18n import t, t_or
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.tktyped import linked_scrollbar
from tabs.social.youtube.shared import history_file
from tabs.social.youtube.state import DownloaderState


class HistoryPart(DownloaderState):
    """Video Downloader: the download history (kept between sessions) and its list."""

    def _load_history(self) -> None:
        try:
            if os.path.isfile(history_file()):
                with open(history_file(), encoding="utf-8") as f:
                    self._history = json.load(f)
        except (OSError, ValueError):
            self._history = []

    def _save_history(self) -> None:
        try:
            with open(history_file(), "w", encoding="utf-8") as f:
                json.dump(self._history, f, indent=2, ensure_ascii=False)
        except (OSError, ValueError):
            pass

    def _append_history(self, title: str, duration: str, url: str, file_path: str) -> None:
        entry = {
            "ts": datetime.now().isoformat(timespec="seconds"),
            "title": title,
            "duration": duration,
            "url": url,
            "file": file_path,
        }
        self._history.append(entry)
        self._save_history()
        self.after(0, self._refresh_history_tree)

    def _build_history_panel(self, root: tk.Frame) -> None:
        hist_hdr = tk.Frame(root, bg=CLR["panel"])
        hist_hdr.pack(fill="x", padx=px(20), pady=px(8, 0))
        self._hist_toggle_btn = tk.Button(
            hist_hdr,
            text=t("youtube.download_history"),
            font=(UI_FONT, 9, "bold"),
            relief="flat",
            cursor="hand2",
            bg=CLR["panel"],
            fg=CLR["fg"],
            activebackground=CLR["panel"],
            activeforeground=CLR["accent"],
            command=self._toggle_history,
            anchor="w",
        )
        self._hist_toggle_btn.pack(side="left", fill="x", expand=True, padx=px(4), pady=px(4))
        tk.Button(
            hist_hdr,
            text=t("youtube.clear_history"),
            relief="flat",
            font=(UI_FONT, 8),
            cursor="hand2",
            bg=CLR["panel"],
            fg=CLR["fgdim"],
            activebackground=CLR["red"],
            activeforeground="white",
            command=self._clear_history,
        ).pack(side="right", padx=px(6))

        self._hist_body = tk.Frame(root, bg=CLR["bg"])
        self._hist_body.pack(fill="x")

        hist_cols = ("date", "title", "duration", "file")
        self._hist_tree = ttk.Treeview(
            self._hist_body, columns=hist_cols, show="headings", height=5
        )
        for col, text, width in (
            ("date", t_or("youtube.col_date", "Date"), 130),
            ("title", t_or("youtube.col_title", "Title"), 260),
            ("duration", t_or("youtube.col_duration", "Duration"), 80),
            ("file", t_or("youtube.col_file", "File"), 220),
        ):
            self._hist_tree.heading(col, text=text)
            self._hist_tree.column(col, width=px(width))
        hist_sb = linked_scrollbar(self._hist_body, self._hist_tree)
        self._hist_tree.pack(side="left", fill="both", expand=True)
        hist_sb.pack(side="right", fill="y")
        self._hist_tree.bind("<Double-1>", self._on_history_dclick)
        self._refresh_history_tree()

    def _toggle_history(self) -> None:
        self._history_visible = not self._history_visible
        if self._history_visible:
            self._hist_body.pack(fill="x")
            self._hist_toggle_btn.config(text=t("youtube.download_history"))
        else:
            self._hist_body.pack_forget()
            self._hist_toggle_btn.config(text="▶  " + t("tab.youtube_downloader"))

    def _refresh_history_tree(self) -> None:
        for item in self._hist_tree.get_children():
            self._hist_tree.delete(item)
        for entry in reversed(self._history[-200:]):
            ts = entry.get("ts", "")
            title = entry.get("title", "")
            dur = entry.get("duration", "")
            fpath = entry.get("file", "")
            self._hist_tree.insert("", tk.END, values=(ts, title[:50], dur, fpath), tags=("entry",))

    def _on_history_dclick(self, event: object) -> None:
        sel = self._hist_tree.selection()
        if not sel:
            return
        vals = self._hist_tree.item(sel[0], "values")
        fpath = vals[3] if vals and len(vals) > 3 else ""
        if not fpath:
            return
        from core.hardware import open_in_explorer, reveal_file

        if os.path.isfile(fpath):
            reveal_file(fpath)
        elif os.path.isdir(fpath):
            open_in_explorer(fpath)

    def _clear_history(self) -> None:
        if messagebox.askyesno(t("msg.clear_history_title"), t("msg.delete_all_history")):
            self._history = []
            self._save_history()
            self._refresh_history_tree()
