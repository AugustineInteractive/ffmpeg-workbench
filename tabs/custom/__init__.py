"""
tabs/custom/ - tabs people make themselves (core/custom_tabs.py has the data).

The window lists them in the sidebar section each sits in (by default its
own, "My tabs"), in the menu bar, on Home (favourites included), in Start's
search and - when a tab takes one file and makes one - as a step of the
All-in-One Builder.  A tab is opened by its id, ``custom:...``.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Iterable
from tkinter import simpledialog

from core import custom_tabs as ct
from core.i18n import t
from core.tools import Category, Key
from core import custom_manage as manage


def open_page(parent: tk.Misc, tab_id: str) -> tk.Widget:
    """The custom tab *tab_id*'s page, built in *parent*."""
    from tabs.custom.page import CustomTab

    return CustomTab(parent, tab_id)


def in_section(category: Category) -> list[ct.TabDesign]:
    """The custom tabs that sit in *category*, in the order they were made."""
    return [d for d in manage.designs() if d.category == category.name]


def name(tab_id: str) -> str:
    found = manage.find(tab_id)
    return found.name if found else t("custom.deleted_tab")


def icon(tab_id: str) -> str:
    found = manage.find(tab_id)
    return found.icon if found else ct.DEFAULT_ICON


def exists(tab_id: str) -> bool:
    return ct.is_custom(tab_id) and manage.find(tab_id) is not None


def new_tab(parent: tk.Misc, section: str = "CUSTOM") -> str:
    """Ask for a new tab's name and make it (ready to use, open to change):
    its id, or "" when the person changed their mind."""
    asked = simpledialog.askstring(
        t("custom.title"), t("custom.new_ask"), initialvalue=t("custom.new_tab"), parent=parent
    )
    if not asked or not asked.strip():
        return ""
    design = ct.starter(asked.strip(), category=section)
    manage.put(design)
    return design.id


def keys_of(values: Iterable[object]) -> list[Key]:
    """Stored tools (favourites, recent ones): the app's (ids, or names from older
    versions) and the custom tabs that still exist, in order, without repeats."""
    from core import tools

    out: list[Key] = []
    for v in values:
        if not isinstance(v, str):
            continue
        key: Key | None = tools.parse(v)
        if key is None and exists(v):
            key = v
        if key is not None and key not in out:
            out.append(key)
    return out


def search(words: str) -> list[ct.TabDesign]:
    """The custom tabs whose name or words hold every one of *words*."""
    wanted = words.casefold().split()
    return [
        d
        for d in manage.designs()
        if wanted and all(w in f"{d.name} {d.blurb}".casefold() for w in wanted)
    ]


__all__ = ["exists", "icon", "in_section", "keys_of", "name", "new_tab", "open_page", "search"]
