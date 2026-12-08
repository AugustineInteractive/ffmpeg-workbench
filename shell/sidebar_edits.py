"""
shell/sidebar_edits.py - what the person's sidebar holds, and the changes they make.

The sidebar, its right-click menus and the "Customise sidebar" window all ask
here what is listed where and under which name, and make their changes here:
each asks what it must (a name, "are you sure?"), then changes the layout
kept in settings (core/sidebar_layout.py), which tells the window to show it.

A tool renamed in the sidebar keeps its own name everywhere else (its page,
the menus, Home and Start), so the sidebar's search finds it by both.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, simpledialog

from core import sidebar_layout as sl
from core.i18n import t
from core.sidebar_layout import FAVOURITES, PINNED, Arranged, Item, Layout
from core.tools import BY_ID, SPECS, Category, Key, ToolId, parse
from tabs.kit import labels

#: the app's own sections, in its order (Category names, as settings keep them)
SECTIONS: tuple[str, ...] = tuple(
    c.name for c in Category if c not in (Category.PINNED, Category.HIDDEN)
)
PINNED_TOOLS: tuple[ToolId, ...] = tuple(s.id for s in SPECS if s.category is Category.PINNED)


def key_of(value: str) -> Key:
    """A stored key as the window opens it: a ToolId, or a custom tab's id."""
    return parse(value) or value


def items() -> list[Item]:
    """Every tool the sections list (not the pinned ones), with its own section:
    the app's, then the person's custom tabs."""
    from core import custom_manage as manage

    out = [Item(s.id.value, s.category.name) for s in SPECS if s.in_sidebar]
    out += [
        Item(d.id, d.category if d.category in SECTIONS else "CUSTOM") for d in manage.designs()
    ]
    return out


def arranged(layout: Layout | None = None) -> Arranged:
    """The sidebar as it is now."""
    return sl.arrange(
        sl.load() if layout is None else layout,
        items(),
        sections=SECTIONS,
        pinned=[p.value for p in PINNED_TOOLS],
        favourites=sl.favourites(),
    )


def home_of(key: str) -> str:
    """The section *key* belongs to when nobody moved it."""
    return next((i.home for i in items() if i.key == key), "CUSTOM")


# ── Names ─────────────────────────────────────────────────────────────────────
def own_name(key: Key) -> str:
    """What the app calls *key* (translated), whatever the sidebar calls it."""
    return labels.page(key)


def tool_name(key: Key, layout: Layout) -> str:
    """What the sidebar calls *key*."""
    return layout.names.get(str(key)) or own_name(key)


def search_text(key: Key, layout: Layout) -> str:
    """What the search box looks in: the id, the sidebar's name, the tool's own
    name in this language and in English."""
    english = BY_ID[key].name if isinstance(key, ToolId) else ""
    return " ".join((str(key), tool_name(key, layout), own_name(key), english)).casefold()


def section_name(section_id: str, layout: Layout) -> str:
    """A section's name as typed (to rename it): the person's, or the app's."""
    name = layout.section_names.get(section_id)
    if name:
        return name
    if section_id == FAVOURITES:
        return t("sidebar.favourites")
    if section_id == PINNED:
        return t("sidebar.pinned")
    return labels.menu_section(Category[section_id]) if section_id in SECTIONS else section_id


def heading(section_id: str, layout: Layout) -> str:
    """A section's heading in the sidebar: in capitals, as the app's are."""
    if section_id in SECTIONS and section_id not in layout.section_names:
        return labels.section(Category[section_id])
    return labels.capitals(section_name(section_id, layout))


# ── Changes ───────────────────────────────────────────────────────────────────
def rename_tool(parent: tk.Misc, key: Key) -> None:
    layout = sl.load()
    asked = simpledialog.askstring(
        t("sidebar.rename_title"),
        t("sidebar.rename_tool_ask", name=own_name(key)),
        initialvalue=tool_name(key, layout),
        parent=parent,
    )
    if asked is not None:
        name = "" if sl.tidy(asked) == own_name(key) else asked
        sl.change(lambda lay: sl.rename_tool(lay, str(key), name))


def rename_section(parent: tk.Misc, section_id: str) -> None:
    layout = sl.load()
    asked = simpledialog.askstring(
        t("sidebar.rename_title"),
        t("sidebar.rename_section_ask"),
        initialvalue=section_name(section_id, layout),
        parent=parent,
    )
    if asked is not None:
        default = section_name(section_id, Layout())
        name = "" if sl.tidy(asked) == default else asked
        sl.change(lambda lay: sl.rename_section(lay, section_id, name))


def new_section(parent: tk.Misc, key: Key | None = None) -> str:
    """Ask a new section's name and make it (moving *key* into it): its id, or ""."""
    asked = simpledialog.askstring(
        t("sidebar.new_section_title"), t("sidebar.new_section_ask"), parent=parent
    )
    if not asked or not sl.tidy(asked):
        return ""
    layout, section_id = sl.new_section(sl.load(), asked)
    if key is not None:
        layout = sl.move_tool(layout, str(key), section_id, home_of(str(key)))
    sl.save(layout)
    return section_id


def delete_section(parent: tk.Misc, section_id: str) -> None:
    layout = sl.load()
    if section_id not in layout.own_sections:
        return
    if messagebox.askyesno(
        t("sidebar.delete_section_title"),
        t("sidebar.delete_section_ask", name=section_name(section_id, layout)),
        parent=parent,
    ):
        sl.change(lambda lay: sl.delete_section(lay, section_id))


def move_tool(key: Key, to: str) -> None:
    sl.change(lambda lay: sl.move_tool(lay, str(key), to, home_of(str(key))))


def shift_tool(key: Key, section_id: str, step: int) -> None:
    """*key* up (-1) or down (+1) in the section it is shown in."""
    if section_id == FAVOURITES:
        sl.shift_favourite(str(key), step)
        return
    layout = sl.load()
    section = arranged(layout).section(section_id)
    if section is not None:
        sl.change(lambda lay: sl.shift_tool(lay, section, str(key), step))


def shift_section(section_id: str, step: int) -> None:
    layout = sl.load()
    order = arranged(layout).order
    sl.change(lambda lay: sl.shift_section(lay, order, section_id, step))


def hide(key: Key) -> None:
    sl.change(lambda lay: sl.hide(lay, str(key)))


def show(key: Key) -> None:
    sl.change(lambda lay: sl.show(lay, str(key)))


def show_all() -> None:
    sl.change(sl.show_all)


def toggle_favourite(key: Key) -> None:
    sl.set_favourite(str(key), not sl.is_favourite(str(key)))


def reset(parent: tk.Misc) -> bool:
    """ "Reset sidebar": everything back as the app has it (after asking)."""
    if not messagebox.askyesno(t("sidebar.reset_title"), t("sidebar.reset_ask"), parent=parent):
        return False
    sl.save(Layout())
    return True


def can_move(key: Key) -> bool:
    """The pinned tools stay above the search box."""
    return key not in PINNED_TOOLS
