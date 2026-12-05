"""
shell/visits.py - where the person has been: the recently used tools (newest
first, for the Start page and "start on the last tool"), and the tools opened
in this session for Alt+Left / Alt+Right.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from core import settings, tools
from core.tools import Category, ToolId


class Visits:
    """*window* schedules the save of the recent tools (two quiet seconds after
    the last switch, not on every click)."""

    def __init__(self, window: tk.Misc) -> None:
        self._window = window
        self.recent: list[ToolId] = tools.parse_all(settings.RECENT_TOOLS.get())
        self._save_job: str | None = None
        self._history: list[ToolId] = []  # tools opened, for Alt+Left / Alt+Right
        self._at = -1
        self._walking = False

    def opened(self, tool: ToolId) -> None:
        """*tool* is on show: it's the most recent, and the next step in the history."""
        self._remember(tool)
        self._note(tool)

    def _remember(self, tool: ToolId) -> None:
        """Recently used tools, newest first (the Start page lists them).  Saved
        after two quiet seconds rather than on every click (High Performance
        Python: one settings write per page switch was the app's only disk churn)."""
        if tools.spec(tool).category is Category.HIDDEN:
            return
        self.recent = [tool, *(t for t in self.recent if t is not tool)][:8]
        if self._save_job is not None:
            self._window.after_cancel(self._save_job)
        self._save_job = self._window.after(2000, self.save)

    def save(self) -> None:
        self._save_job = None
        settings.RECENT_TOOLS.set([t.value for t in self.recent])

    def save_now(self) -> None:
        """The app is closing: a save still waiting happens now."""
        if self._save_job is not None:
            self.save()

    def step(self, by: int, show: Callable[[ToolId], object]) -> None:
        """The tool opened *by* steps before (negative) or after this one, shown."""
        at = self._at + by
        if 0 <= at < len(self._history):
            self._at = at
            self._walking = True
            try:
                show(self._history[at])
            finally:
                self._walking = False

    def _note(self, tool: ToolId) -> None:
        if self._walking:
            return
        if self._history and self._history[self._at] is tool:
            return
        del self._history[self._at + 1 :]
        self._history.append(tool)
        del self._history[:-50]
        self._at = len(self._history) - 1
