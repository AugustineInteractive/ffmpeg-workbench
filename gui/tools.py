"""gui/tools.py - the tools as the window lists them: their names (in the person's
language), icons, and the sidebar as the person arranged it (core/sidebar_layout.py:
sections, order, names, favourites, hidden tools - the same settings as 1.4).

QML: ``Tools.title(key)``, ``Tools.icon(key)``, ``Tools.sidebar`` (the sections,
each with its tools), ``Tools.pinned``, ``Tools.favourite(key, on)`` ...
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import custom_manage as manage
from core import custom_tabs as ct
from core import sidebar_layout as sl
from core.i18n import t
from core.sidebar_layout import FAVOURITES, PINNED
from core.tools import BY_ID, SPECS, Category, Key, ToolId, parse, spec
from gui import icons

_SECTION_KEYS: dict[Category, str] = {
    Category.CUTTING: "cat.cutting",
    Category.SOCIAL: "cat.social",
    Category.AUDIO: "cat.audio",
    Category.TRANSCODER: "cat.transcoder",
    Category.VISUALS: "cat.visuals",
    Category.SETTINGS: "cat.settings",
    Category.CUSTOM: "cat.custom",
}

#: the app's own sections, in its order (Category names, as settings keep them)
SECTIONS: tuple[str, ...] = tuple(
    c.name for c in Category if c not in (Category.PINNED, Category.HIDDEN)
)
PINNED_TOOLS: tuple[ToolId, ...] = tuple(s.id for s in SPECS if s.category is Category.PINNED)


def key_of(value: str) -> Key:
    return parse(value) or value


def tool_name(key: Key) -> str:
    """A tool's own name as shown, translated when a translation exists."""
    if not isinstance(key, ToolId):
        found = manage.find(str(key))
        return found.name if found else t("custom.deleted_tab")
    name = spec(key).name
    slug = re.sub(
        r"_+",
        "_",
        name.lower()
        .replace(" ", "_")
        .replace("-", "_")
        .replace("/", "_")
        .replace("&", "")
        .strip("_"),
    )
    translated = t("tab." + slug)
    return name if translated.startswith("tab.") else translated


def section_title(section_id: str, layout: sl.Layout) -> str:
    """A section's heading, as the person named it or the app does (not in capitals:
    the QML sets the case)."""
    own = layout.section_names.get(section_id)
    if own:
        return own
    if section_id == FAVOURITES:
        return t("sidebar.favourites")
    if section_id == PINNED:
        return t("sidebar.pinned")
    if section_id in SECTIONS:
        key = _SECTION_KEYS.get(Category[section_id])
        text = t(key) if key else Category[section_id].value
        return text.title() if text.isupper() else text
    return section_id


def capitals(text: str) -> str:
    """*text* in capitals (Greek capitals drop their accents, as Greek is set)."""
    upper = unicodedata.normalize("NFD", text.upper())
    return unicodedata.normalize("NFC", re.sub("(?<=[Ͱ-Ͽ])́", "", upper))


def items() -> list[sl.Item]:
    out = [sl.Item(s.id.value, s.category.name) for s in SPECS if s.in_sidebar]
    out += [
        sl.Item(d.id, d.category if d.category in SECTIONS else "CUSTOM") for d in manage.designs()
    ]
    return out


def arranged(layout: sl.Layout | None = None) -> sl.Arranged:
    return sl.arrange(
        sl.load() if layout is None else layout,
        items(),
        sections=SECTIONS,
        pinned=[p.value for p in PINNED_TOOLS],
        favourites=sl.favourites(),
    )


class Tools(QObject):
    """The tools for QML (registered as the singleton ``Tools``)."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._sidebar: list[dict[str, Any]] = []
        self._pinned: list[dict[str, Any]] = []
        self._hidden_count = 0
        from gui.sidebar_edits import SidebarEdits

        self._edits = SidebarEdits()
        self.refresh()
        sl.on_change(self.refresh)
        manage.on_change(self.refresh)

    def _entry(self, key: str, layout: sl.Layout) -> dict[str, Any]:
        k = key_of(key)
        own = tool_name(k)
        english = BY_ID[k].name if isinstance(k, ToolId) else ""
        shown = layout.names.get(key) or own
        return {
            "key": key,
            "title": shown,
            "icon": icons.tool(key),
            "search": " ".join((key, shown, own, english)).casefold(),
            "favourite": key in sl.favourites(),
            "custom": ct.is_custom(key),
        }

    def refresh(self) -> None:
        layout = sl.load()
        a = arranged(layout)
        self._pinned = [self._entry(k, layout) for k in a.pinned]
        sections: list[dict[str, Any]] = []
        if a.favourites:
            sections.append(
                {
                    "id": FAVOURITES,
                    "title": section_title(FAVOURITES, layout),
                    "heading": capitals(section_title(FAVOURITES, layout)),
                    "icon": icons.section(FAVOURITES),
                    "own": False,
                    "items": [self._entry(k, layout) for k in a.favourites],
                }
            )
        for s in a.sections:
            sections.append(
                {
                    "id": s.id,
                    "title": section_title(s.id, layout),
                    "heading": capitals(section_title(s.id, layout)),
                    "icon": icons.section(s.id),
                    "own": s.own,
                    "items": [self._entry(k, layout) for k in s.keys],
                }
            )
        self._sidebar = sections
        self._hidden_count = len(a.hidden)
        self.changed.emit()

    def _get_sidebar(self) -> list[dict[str, Any]]:
        return self._sidebar

    def _get_pinned(self) -> list[dict[str, Any]]:
        return self._pinned

    def _get_edits(self) -> QObject:
        return self._edits

    def _get_hidden_count(self) -> int:
        return self._hidden_count

    edits = Property(QObject, _get_edits, constant=True)  # type: ignore[assignment]
    hiddenCount = Property(int, _get_hidden_count, notify=changed)  # type: ignore[assignment]
    sidebar = Property("QVariantList", _get_sidebar, notify=changed)  # type: ignore[assignment]
    pinned = Property("QVariantList", _get_pinned, notify=changed)  # type: ignore[assignment]

    @Slot(result="QVariantList")
    def menus(self) -> list[dict[str, Any]]:
        """The menu bar's tool menus: one per section (the app's own), each with its
        tools and the person's custom tabs in it."""
        from core import hotkeys as hk
        from core.tools import sidebar

        out: list[dict[str, Any]] = []
        layout = sl.load()
        for category in Category:
            if category in (Category.PINNED, Category.HIDDEN):
                continue
            entries: list[dict[str, Any]] = []
            for one in sidebar(category):
                aid = f"go.{one.id.value}"
                entries.append(
                    {
                        "key": one.id.value,
                        "title": tool_name(one.id),
                        "icon": icons.tool(one.id.value),
                        "shortcut": hk.label(aid) if aid in hk.BY_ID else "",
                    }
                )
            for d in manage.designs():
                if d.category == category.name:
                    entries.append({"key": d.id, "title": d.name, "icon": "puzzle", "shortcut": ""})
            out.append({"title": section_title(category.name, layout), "items": entries})
        return out

    @Slot(str, result=str)
    def title(self, key: str) -> str:
        if not key:
            return ""
        layout = sl.load()
        return layout.names.get(key) or tool_name(key_of(key))

    @Slot(str, result=str)
    def icon(self, key: str) -> str:
        return icons.tool(key) if key else ""

    @Slot(str, result=str)
    def section(self, key: str) -> str:
        k = key_of(key)
        return spec(k).category.name if isinstance(k, ToolId) else "CUSTOM"

    @Slot(str, result=bool)
    def isFavourite(self, key: str) -> bool:
        return key in sl.favourites()

    @Slot(float, result=str)
    def clock(self, seconds: float) -> str:
        """1:02:03.4 / 2:03.4, as previews and time bars show a moment."""
        from gui.kit.timeline import clock

        return clock(seconds)

    @Slot(str, str, result=str)
    def newTab(self, name: str, section: str = "CUSTOM") -> str:
        """A new custom tab called *name* in *section* (ready to use, open to change):
        its id ("" for no name).  Open it with App's page(id)."""
        if not name.strip():
            return ""
        design = ct.starter(name.strip(), category=section or "CUSTOM")
        manage.put(design)
        return design.id
