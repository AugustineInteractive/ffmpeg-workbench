"""Custom tabs: keeping the designs (core/custom_tabs.py), and telling the window
when one is made, changed, moved or deleted (so the sidebar, the menus and
Home show it as it is now)."""

from __future__ import annotations

import logging
from collections.abc import Callable

from core import custom_tabs as ct
from core import settings

logger = logging.getLogger("crossfader.custom_tabs")

_heard: list[Callable[[], object]] = []


def on_change(heard: Callable[[], object]) -> None:
    """Call *heard()* after any tab is made, changed, moved or deleted."""
    _heard.append(heard)


def _tell() -> None:
    for heard in list(_heard):
        try:
            heard()
        except Exception:  # one listener's bug must not stop the others
            logger.exception("custom tabs: a listener failed")


def designs() -> list[ct.TabDesign]:
    return ct.load()


def find(tab_id: str) -> ct.TabDesign | None:
    return next((d for d in ct.load() if d.id == tab_id), None)


def put(design: ct.TabDesign, *, quiet: bool = False) -> None:
    """Keep *design* (a new one goes last); *quiet*: the window needn't hear
    (its blocks changed, not its name, icon or section)."""
    all_ = ct.load()
    for i, d in enumerate(all_):
        if d.id == design.id:
            all_[i] = design
            break
    else:
        all_.append(design)
    ct.save(all_)
    if not quiet:
        _tell()


def remove(tab_id: str) -> None:
    ct.save([d for d in ct.load() if d.id != tab_id])
    favs = settings.FAVOURITE_TABS.get()
    if tab_id in favs:
        settings.FAVOURITE_TABS.set([f for f in favs if f != tab_id])
    recent = settings.RECENT_TOOLS.get()
    if tab_id in recent:
        settings.RECENT_TOOLS.set([r for r in recent if r != tab_id])
    _tell()


def is_favourite(tab_id: str) -> bool:
    return tab_id in settings.FAVOURITE_TABS.get()


def set_favourite(tab_id: str, on: bool) -> None:
    favs = [f for f in settings.FAVOURITE_TABS.get() if f != tab_id]
    settings.FAVOURITE_TABS.set([*favs, tab_id] if on else favs)
    _tell()
