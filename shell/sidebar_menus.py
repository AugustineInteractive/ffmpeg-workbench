"""
shell/sidebar_menus.py - the sidebar's right-click menus.

On a tool: Rename, Move to (any section, or a new one), Move up / down,
Favourites, Hide.  On a section's heading: Rename, Move up / down, New
section, Delete (the person's own).  On "Hidden tabs (n)": each hidden tool,
to show it again.  Every menu ends with "Customise sidebar…".  What each item
does is in shell/sidebar_edits.py.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import partial

from core import sidebar_layout as sl
from core.i18n import t
from core.sidebar_layout import FAVOURITES, PINNED
from core.skins import Skin
from core.tools import Key
from shell import sidebar_edits as edits


def popup(parent: tk.Misc, skin: Skin) -> tk.Menu:
    """An empty menu in the skin's colours."""
    return tk.Menu(
        parent,
        tearoff=0,
        bg=skin["panel"],
        fg=skin["fg"],
        activebackground=skin["accent"],
        activeforeground="#FFFFFF",
        relief="flat",
        bd=0,
    )


def post(menu: tk.Menu, x: int, y: int) -> None:
    """Show *menu* at the screen point (x, y)."""
    try:
        menu.tk_popup(x, y)
    finally:
        menu.grab_release()


def tool_menu(
    parent: tk.Misc, skin: Skin, key: Key, section_id: str, customise: Callable[[], object]
) -> tk.Menu:
    """The menu of *key*'s row in section *section_id*."""
    menu = popup(parent, skin)
    menu.add_command(label=t("sidebar.rename"), command=partial(edits.rename_tool, parent, key))
    if edits.can_move(key):
        menu.add_cascade(label=t("sidebar.move_to"), menu=_move_menu(menu, skin, key))
        _up_down(menu, partial(edits.shift_tool, key, section_id))
    starred = sl.is_favourite(str(key))
    menu.add_command(
        label=t("sidebar.unfavourite") if starred else t("sidebar.favourite"),
        command=partial(edits.toggle_favourite, key),
    )
    menu.add_command(label=t("sidebar.hide"), command=partial(edits.hide, key))
    menu.add_separator()
    menu.add_command(label=t("sidebar.customise"), command=customise)
    return menu


def _move_menu(parent: tk.Menu, skin: Skin, key: Key) -> tk.Menu:
    """Every section (the one *key* is in ticked), then a new one."""
    layout = sl.load()
    now = edits.arranged(layout)
    here = now.section_of(str(key))
    menu = popup(parent, skin)
    for section_id in now.order:
        name = edits.section_name(section_id, layout)
        menu.add_command(
            label=f"✓  {name}" if section_id == here else f"     {name}",
            command=partial(edits.move_tool, key, section_id),
        )
    menu.add_separator()
    menu.add_command(
        label=t("sidebar.new_section"), command=partial(edits.new_section, parent, key)
    )
    return menu


def _up_down(menu: tk.Menu, shift: Callable[[int], object]) -> None:
    menu.add_command(label=t("sidebar.move_up"), command=partial(shift, -1))
    menu.add_command(label=t("sidebar.move_down"), command=partial(shift, 1))


def section_menu(
    parent: tk.Misc, skin: Skin, section_id: str, customise: Callable[[], object]
) -> tk.Menu:
    """The menu of a section's heading."""
    menu = popup(parent, skin)
    menu.add_command(
        label=t("sidebar.rename"), command=partial(edits.rename_section, parent, section_id)
    )
    if section_id not in (FAVOURITES, PINNED):
        _up_down(menu, partial(edits.shift_section, section_id))
    menu.add_command(label=t("sidebar.new_section"), command=partial(edits.new_section, parent))
    if section_id in sl.load().own_sections:
        menu.add_command(
            label=t("sidebar.delete_section"),
            command=partial(edits.delete_section, parent, section_id),
        )
    menu.add_separator()
    menu.add_command(label=t("sidebar.customise"), command=customise)
    menu.add_command(label=t("sidebar.reset"), command=partial(edits.reset, parent))
    return menu


def hidden_menu(parent: tk.Misc, skin: Skin, customise: Callable[[], object]) -> tk.Menu:
    """ "Hidden tabs (n)": show one again, or all of them."""
    menu = popup(parent, skin)
    layout = sl.load()
    for key in edits.arranged(layout).hidden:
        tool = edits.key_of(key)
        menu.add_command(
            label=t("sidebar.show_again", name=edits.tool_name(tool, layout)),
            command=partial(edits.show, tool),
        )
    menu.add_separator()
    menu.add_command(label=t("sidebar.show_all"), command=edits.show_all)
    menu.add_command(label=t("sidebar.customise"), command=customise)
    return menu


def entry(menu: tk.Menu, label: str) -> int | None:
    """The index of *menu*'s item whose label is *label* (for keys and tests)."""
    end = menu.index("end")
    for i in range(0 if end is None else end + 1):
        if menu.type(i) in ("command", "cascade") and menu.entrycget(i, "label") == label:
            return i
    return None
