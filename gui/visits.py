"""gui/visits.py - where the person has been: the recently used tools, newest
first (the Start page lists them; "start on the last tool" opens the first).
Saved after two quiet seconds rather than on every switch."""

from __future__ import annotations

from core import custom_manage as manage
from core import custom_tabs as ct
from core import recent, settings, tools, ui
from core.tools import Category, ToolId


def _known(key: str) -> bool:
    """*key* is a tool (or a custom tab that still exists)."""
    if tools.parse(key) is not None:
        return True
    return ct.is_custom(key) and manage.find(key) is not None


class Visits:
    def __init__(self) -> None:
        self.recent: list[str] = []
        for value in settings.RECENT_TOOLS.get():
            tool = tools.parse(value) if isinstance(value, str) else None
            key = tool.value if tool is not None else str(value)
            if key not in self.recent and _known(key):
                self.recent.append(key)
        self._waiting = False

    def opened(self, key: str) -> None:
        """*key* is on show: it's the most recent (pages reached from elsewhere -
        Start, Home - aren't tools, so they don't count)."""
        tool = tools.parse(key)
        if tool is None and not _known(key):
            return
        if isinstance(tool, ToolId) and tools.spec(tool).category is Category.HIDDEN:
            return
        self.recent = recent.with_tool(self.recent, key)
        if not self._waiting:
            self._waiting = True
            ui.after(2000, self.save)

    def save(self) -> None:
        self._waiting = False
        settings.RECENT_TOOLS.set(list(self.recent))

    def save_now(self) -> None:
        """The app is closing: a save still waiting happens now."""
        if self._waiting:
            self.save()
