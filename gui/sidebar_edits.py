"""gui/sidebar_edits.py - the changes a person makes to the sidebar: rename a tool
or a section, move a tool (to another section, a new one, up or down), star it,
hide it (and show it again), make or delete sections of their own, put it all
back.  QML: ``Tools.edits.<slot>``; core/sidebar_layout.py keeps it all (the
same settings as 1.4)."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Slot

from core import sidebar_layout as sl
from core.i18n import t
from core.sidebar_layout import FAVOURITES, PINNED, Layout
from gui import tools as tl
from gui.kit import dialogs


def _home_of(key: str) -> str:
    return next((i.home for i in tl.items() if i.key == key), "CUSTOM")


class SidebarEdits(QObject):
    @Slot(str, result=bool)
    def canMove(self, key: str) -> bool:
        """The pinned tools stay above the search box."""
        return key not in {p.value for p in tl.PINNED_TOOLS}

    @Slot(str, result=bool)
    def ownSection(self, section_id: str) -> bool:
        return section_id in sl.load().own_sections

    @Slot(result="QVariantList")
    def sections(self) -> list[dict[str, Any]]:
        """Every section a tool can be moved to, in the sidebar's order."""
        layout = sl.load()
        return [
            {"id": sid, "title": tl.section_title(sid, layout)} for sid in tl.arranged(layout).order
        ]

    @Slot(str, result=str)
    def sectionOf(self, key: str) -> str:
        return tl.arranged().section_of(key) or ""

    @Slot(result="QVariantList")
    def hidden(self) -> list[dict[str, Any]]:
        layout = sl.load()
        out: list[dict[str, Any]] = []
        for key in tl.arranged(layout).hidden:
            name = layout.names.get(key) or tl.tool_name(tl.key_of(key))
            out.append({"key": key, "title": name})
        return out

    @Slot(str)
    def renameTool(self, key: str) -> None:
        layout = sl.load()
        own = tl.tool_name(tl.key_of(key))
        asked = dialogs.askstring(
            t("sidebar.rename_title"),
            t("sidebar.rename_tool_ask", name=own),
            initialvalue=layout.names.get(key) or own,
        )
        if asked is not None:
            name = "" if sl.tidy(asked) == own else asked
            sl.change(lambda lay: sl.rename_tool(lay, key, name))

    @Slot(str)
    def renameSection(self, section_id: str) -> None:
        layout = sl.load()
        asked = dialogs.askstring(
            t("sidebar.rename_title"),
            t("sidebar.rename_section_ask"),
            initialvalue=tl.section_title(section_id, layout),
        )
        if asked is not None:
            default = tl.section_title(section_id, Layout())
            name = "" if sl.tidy(asked) == default else asked
            sl.change(lambda lay: sl.rename_section(lay, section_id, name))

    @Slot(str, result=str)
    def newSection(self, key: str = "") -> str:
        """Ask a new section's name and make it (moving *key* into it): its id, or ""."""
        asked = dialogs.askstring(t("sidebar.new_section_title"), t("sidebar.new_section_ask"))
        if not asked or not sl.tidy(asked):
            return ""
        layout, section_id = sl.new_section(sl.load(), asked)
        if key:
            layout = sl.move_tool(layout, key, section_id, _home_of(key))
        sl.save(layout)
        return section_id

    @Slot(str)
    def deleteSection(self, section_id: str) -> None:
        layout = sl.load()
        if section_id not in layout.own_sections:
            return
        if dialogs.askyesno(
            t("sidebar.delete_section_title"),
            t("sidebar.delete_section_ask", name=tl.section_title(section_id, layout)),
        ):
            sl.change(lambda lay: sl.delete_section(lay, section_id))

    @Slot(str, str)
    def moveTool(self, key: str, to: str) -> None:
        sl.change(lambda lay: sl.move_tool(lay, key, to, _home_of(key)))

    @Slot(str, str, int)
    def shiftTool(self, key: str, section_id: str, step: int) -> None:
        if section_id == FAVOURITES:
            sl.shift_favourite(key, step)
            return
        section = tl.arranged().section(section_id)
        if section is not None:
            sl.change(lambda lay: sl.shift_tool(lay, section, key, step))

    @Slot(str, int)
    def shiftSection(self, section_id: str, step: int) -> None:
        if section_id in (FAVOURITES, PINNED):
            return
        order = tl.arranged().order
        sl.change(lambda lay: sl.shift_section(lay, order, section_id, step))

    @Slot(str)
    def hide(self, key: str) -> None:
        sl.change(lambda lay: sl.hide(lay, key))

    @Slot(str)
    def show(self, key: str) -> None:
        sl.change(lambda lay: sl.show(lay, key))

    @Slot()
    def showAll(self) -> None:
        sl.change(sl.show_all)

    @Slot(str)
    def toggleFavourite(self, key: str) -> None:
        sl.set_favourite(key, not sl.is_favourite(key))

    @Slot(result=bool)
    def reset(self) -> bool:
        if not dialogs.askyesno(t("sidebar.reset_title"), t("sidebar.reset_ask")):
            return False
        sl.save(Layout())
        return True
