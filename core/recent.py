"""core/recent.py - the files opened lately (File > Recent Files, the Start page)
and which page the app opens on (Settings > Defaults, "Start the app on")."""

from __future__ import annotations

import os
from collections.abc import Sequence

from core import settings
from core.settings import StartPage

MAX_FILES = 10
MAX_TOOLS = 8


def remember_file(path: str) -> None:
    """Put *path* at the top of Recent Files."""
    path = os.path.normpath(path)
    with settings.transaction() as data:
        recent = [
            r
            for r in data.get("recent_files", [])
            if isinstance(r, str) and os.path.normpath(r) != path
        ]
        data["recent_files"] = [path, *recent][:MAX_FILES]


def files(limit: int = MAX_FILES) -> list[str]:
    """The recent files that are still there, newest first."""
    return [p for p in settings.RECENT_FILES.get() if os.path.isfile(p)][:limit]


def with_tool(recent: Sequence[str], tool: str) -> list[str]:
    """*recent* (tools, newest first) with *tool* the newest."""
    return [tool, *(t for t in recent if t != tool)][:MAX_TOOLS]


def first_page(recent: Sequence[str]) -> str:
    """The page the app opens on: Start, Home, or the tool used last (*recent*,
    newest first; Start when there's none)."""
    choice = settings.START_PAGE.get()
    if choice == StartPage.HOME:
        return "home"
    if choice == StartPage.LAST and recent:
        return recent[0]
    return "start"
