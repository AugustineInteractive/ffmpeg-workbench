"""Start: what a card shows - a goal (its icon, title, what it's for) or a tool
(its icon, name, why it fits) - as data for QML."""

from __future__ import annotations

from core import catalog, tools
from core import custom_manage as manage
from core import custom_tabs as ct
from gui import icons
from gui.tools import tool_name

#: each goal's icon (Lucide; the Tk page drew the catalogue's emoji)
GOAL_ICONS: dict[str, str] = {
    "cut": "scissors",
    "smaller": "minimize-2",
    "social": "smartphone",
    "convert": "refresh-cw",
    "text": "captions",
    "sound": "volume-2",
    "music": "music",
    "look": "palette",
    "repair": "wrench",
    "motion": "gauge",
    "combine": "combine",
    "privacy": "eye-off",
    "get": "download",
    "manage": "folder-cog",
}


def goal_card(g: catalog.Goal) -> dict[str, str]:
    return {
        "key": g.key,
        "icon": GOAL_ICONS.get(g.key, "sparkles"),
        "title": catalog.goal_title(g),
        "blurb": catalog.goal_blurb(g),
    }


def goals() -> list[dict[str, str]]:
    return [goal_card(g) for g in catalog.GOALS]


def tool_card(name: str, reason: str = "") -> dict[str, str] | None:
    """Tool *name* (its English name, as the catalogue keeps it, or a custom tab's
    id) as a card; None when there's no such tool any more."""
    info = catalog.TOOLS.get(name)
    if info is not None:
        return {
            "name": name,
            "key": info.id.value,
            "title": tool_name(info.id),
            "icon": icons.tool(info.id.value),
            "blurb": catalog.tool_blurb(name),
            "reason": reason,
        }
    mine = manage.find(name) if ct.is_custom(name) else None
    if mine is None:
        return None
    return {
        "name": name,
        "key": name,
        "title": mine.name,
        "icon": "puzzle",
        "blurb": mine.blurb,
        "reason": reason,
    }


def tool_cards(names: list[str] | tuple[str, ...]) -> list[dict[str, str]]:
    return [c for c in (tool_card(n) for n in names) if c is not None]


def hits(text: str) -> list[str]:
    """The tools whose words match *text*, best first, then the custom tabs that do."""
    wanted = text.casefold().split()
    mine = [
        d.id
        for d in manage.designs()
        if wanted and all(w in f"{d.name} {d.blurb}".casefold() for w in wanted)
    ]
    return catalog.search(text) + mine


def recent_tool(key: str) -> dict[str, str] | None:
    """A tool used lately, for the list beside the file area (the app's own
    tools only, as 1.4 listed them)."""
    tool = tools.parse(key)
    if tool is None or tools.spec(tool).name not in catalog.TOOLS:
        return None
    return {"key": tool.value, "title": tool_name(tool), "icon": icons.tool(tool.value)}
