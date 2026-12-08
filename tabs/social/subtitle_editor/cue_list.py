"""Subtitle Editor: the list of lines - number, start, end and words - with
lines that overlap another one marked."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import ttk
from typing import Literal

from core import ffmpeg as ff
from core.i18n import t
from core.scaling import px
from core.subdoc import Cue, SubDoc
from tabs.base_tab import CLR
from tabs.kit.tktyped import linked_scrollbar

COLUMNS = ("n", "start", "end", "text")


def _one_row(text: str) -> str:
    return "  ⏎  ".join(row for row in text.split("\n"))


class CueList:
    """The lines of a document; *on_select()* is told when the chosen lines change."""

    def __init__(self, parent: tk.Misc, on_select: Callable[[], object]) -> None:
        self.frame = tk.Frame(parent)
        self.tree = ttk.Treeview(
            self.frame, columns=COLUMNS, show="headings", selectmode="extended", height=12
        )
        columns: tuple[tuple[str, str, int, Literal["e", "center", "w"]], ...] = (
            ("n", "subtitle_editor.col_number", 46, "e"),
            ("start", "subtitle_editor.col_start", 96, "center"),
            ("end", "subtitle_editor.col_end", 96, "center"),
            ("text", "subtitle_editor.col_text", 300, "w"),
        )
        for col, key, width, anchor in columns:
            self.tree.heading(col, text=t(key))
            self.tree.column(col, width=px(width), anchor=anchor, stretch=col == "text")
        self.tree.tag_configure("overlap", foreground=CLR["orange"])
        bar = linked_scrollbar(self.frame, self.tree)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self._on_select = on_select
        self._shown: tuple[Cue, ...] = ()
        self._marked: frozenset[int] = frozenset()
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._on_select())

    # ── Showing a document ───────────────────────────────────────────
    def _values(self, row: int, c: Cue, overlaps: bool) -> tuple[object, ...]:
        start = ff.format_time(c.start / 1000, always_hours=True)
        end = ff.format_time(c.end / 1000, always_hours=True)
        return (f"⚠ {row + 1}" if overlaps else row + 1, start, end, _one_row(c.text))

    def fill(self, doc: SubDoc, overlaps: frozenset[int], select: Sequence[int]) -> None:
        """Show *doc* (only the rows that changed, when the count is the same)
        with *select* chosen."""
        if len(doc.cues) == len(self._shown):
            for row, c in enumerate(doc.cues):
                hit = row in overlaps
                if c is not self._shown[row] or hit != (row in self._marked):
                    tags = ("overlap",) if hit else ()
                    self.tree.item(str(row), values=self._values(row, c, hit), tags=tags)
        else:
            self.tree.delete(*self.tree.get_children())
            for row, c in enumerate(doc.cues):
                hit = row in overlaps
                values, tags = self._values(row, c, hit), ("overlap",) if hit else ()
                self.tree.insert("", "end", iid=str(row), values=values, tags=tags)
        self._shown, self._marked = doc.cues, overlaps
        self.select(select)

    def clear(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self._shown, self._marked = (), frozenset()

    # ── The chosen lines ─────────────────────────────────────────────
    def selected(self) -> list[int]:
        return sorted(int(iid) for iid in self.tree.selection())

    def select(self, rows: Sequence[int]) -> None:
        """Choose *rows* (those that exist) and scroll the first into view."""
        wanted = sorted({r for r in rows if 0 <= r < len(self._shown)})
        if wanted != self.selected():
            self.tree.selection_set([str(r) for r in wanted])
        if wanted:
            self.tree.see(str(wanted[0]))
