"""gui/visits.py - where the person has been: the recently used tools (newest
first, for the Start page and "start on the last tool"), and the tools opened in
this session for Alt+Left / Alt+Right."""

from __future__ import annotations

from collections.abc import Callable

from core import settings, tools, ui
from core.tools import Category, ToolId, parse


def _key(value: str) -> str:
    tool = parse(value)
    return tool.value if tool is not None else value


class Visits:
    def __init__(self) -> None:
        self.recent: list[str] = [_key(str(v)) for v in settings.RECENT_TOOLS.get()]
        self._save_job = ""
        self._history: list[str] = []
        self._at = -1
        self._walking = False

    def opened(self, key: str) -> None:
        """*key* is on show: the most recent, and the next step in the history."""
        self._remember(key)
        self._note(key)

    def _remember(self, key: str) -> None:
        tool = parse(key)
        if tool is not None and tools.spec(tool).category is Category.HIDDEN:
            return
        self.recent = [key, *(k for k in self.recent if k != key)][:8]
        ui.after_cancel(self._save_job)
        self._save_job = ui.after(2000, self.save)  # after a quiet moment, not every click

    def save(self) -> None:
        self._save_job = ""
        settings.RECENT_TOOLS.set(list(self.recent))

    def save_now(self) -> None:
        if self._save_job:
            self.save()

    def step(self, by: int, show: Callable[[str], object]) -> None:
        """The tool opened *by* steps before (negative) or after this one, shown."""
        at = self._at + by
        if 0 <= at < len(self._history):
            self._at = at
            self._walking = True
            try:
                show(self._history[at])
            finally:
                self._walking = False

    def _note(self, key: str) -> None:
        if self._walking:
            return
        if self._history and self._history[self._at] == key:
            return
        del self._history[self._at + 1 :]
        self._history.append(key)
        del self._history[:-50]
        self._at = len(self._history) - 1

    def first_page(self) -> str:
        """Settings > "Start the app on": Start, Home, or the last tool used."""
        choice = settings.START_PAGE.get()
        if choice == "home":
            return ToolId.HOME.value
        if choice == "last" and self.recent:
            return self.recent[0]
        return ToolId.START.value
