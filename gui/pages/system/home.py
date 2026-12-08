"""Home: every tool as a card, in the sidebar's sections, with the person's
favourites first and the quick tools (Timeline Editor, All-in-One Builder,
Settings) after them.  A card's star adds the tool to the favourites - the same
favourites as the sidebar's, so both show a change at once.  The Custom section
ends with a card that makes a new custom tab."""

from __future__ import annotations

from typing import Any, ClassVar

from PySide6.QtCore import Property, Signal, Slot

from core import catalog, tools
from core import custom_manage as manage
from core import custom_tabs as ct
from core import sidebar_layout as sl
from core.i18n import t, t_or
from core.tools import Category, Key, ToolId
from gui import icons
from gui.bridge import tidy
from gui.kit.page import Page
from gui.tools import section_title, tool_name

#: shown first, one click from Home
QUICK: tuple[ToolId, ...] = (ToolId.TIMELINE_EDITOR, ToolId.ALL_IN_ONE_BUILDER, ToolId.SETTINGS)
#: the card that makes a new custom tab (not a tool)
NEW_TAB = "+new-custom-tab"


def _key(value: str) -> Key | None:
    """A stored key as a tool, or a custom tab that still exists (None: neither)."""
    tool = tools.parse(value)
    if tool is not None:
        return tool
    return value if ct.is_custom(value) and manage.find(value) is not None else None


def card(key: Key, favourites: list[str]) -> dict[str, Any]:
    text = key.value if isinstance(key, ToolId) else key
    if isinstance(key, ToolId):
        blurb = catalog.tool_blurb(tools.spec(key).name)
    else:
        found = manage.find(key)
        blurb = found.blurb if found is not None else ""
    return {
        "key": text,
        "title": tool_name(key),
        "icon": icons.tool(text),
        "blurb": blurb,
        "favourite": text in favourites,
        "new": False,
    }


class HomePage(Page):
    """Every tool (see the module's docstring)."""

    TOOL = ToolId.HOME
    accepted_kinds: ClassVar[tuple[str, ...]] = ()

    sectionsChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._sections: list[dict[str, Any]] = []
        self.refresh()
        sl.on_change(self.refresh)
        manage.on_change(self.refresh)

    def refresh(self) -> None:
        self._sections = self.sections()
        self.sectionsChanged.emit()

    def on_show(self) -> None:
        self.refresh()

    def sections(self) -> list[dict[str, Any]]:
        """[{id, title, icon, items: [card...]}], favourites first, then the quick
        tools, then each of the app's sections (without what's already above)."""
        favs = sl.favourites()
        layout = sl.load()
        out: list[dict[str, Any]] = []
        starred = [k for k in (_key(f) for f in favs) if k is not None]
        if starred:
            out.append(
                {
                    "id": sl.FAVOURITES,
                    "title": t("sidebar.favourites"),
                    "icon": "star",
                    "items": [card(k, favs) for k in starred],
                }
            )
        out.append(
            {
                "id": "QUICK",
                "title": tidy(t_or("home.quick_tools", "⚡  Quick Tools")),
                "icon": "zap",
                "items": [card(k, favs) for k in QUICK],
            }
        )
        for category in Category:
            if category in (Category.PINNED, Category.HIDDEN):
                continue
            keys: list[Key] = [s.id for s in tools.sidebar(category) if s.id not in QUICK]
            keys += [d.id for d in manage.designs() if d.category == category.name]
            items = [card(k, favs) for k in keys]
            if category is Category.CUSTOM:
                items.append(
                    {
                        "key": NEW_TAB,
                        "title": t("custom.add_tab"),
                        "icon": "plus",
                        "blurb": "",
                        "favourite": False,
                        "new": True,
                    }
                )
            if items:
                out.append(
                    {
                        "id": category.name,
                        "title": section_title(category.name, layout),
                        "icon": icons.section(category.name),
                        "items": items,
                    }
                )
        return out

    def _g_sections(self) -> list[dict[str, Any]]:
        return self._sections

    def _g_new_name(self) -> str:
        return t("custom.new_tab")

    shown = Property("QVariantList", _g_sections, notify=sectionsChanged)  # type: ignore[assignment]
    newTabName = Property(str, _g_new_name, notify=sectionsChanged)  # type: ignore[assignment]

    # ── what a card does ────────────────────────────────────────────────────
    def _go(self, key: str) -> Any:
        shell = self.shell()
        return shell.show_page(key) if shell is not None else None

    @Slot(str)
    def openTool(self, key: str) -> None:
        self._go(key)

    @Slot()
    def goStart(self) -> None:
        self._go(ToolId.START.value)

    @Slot(str)
    def toggleFavourite(self, key: str) -> None:
        """The star: the same favourites as the sidebar's (which shows them at once)."""
        sl.set_favourite(key, key not in sl.favourites())

    @Slot(str, result=str)
    def newTab(self, name: str) -> str:
        """Make a custom tab called *name* (ready to use, open to change) and open
        it: its id ("" when no name was given)."""
        if not name.strip():
            return ""
        design = ct.starter(name.strip(), category="CUSTOM")
        manage.put(design)
        self._go(design.id)
        return design.id
