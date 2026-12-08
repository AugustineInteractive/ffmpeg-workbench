"""
core/sidebar_layout.py - the person's own sidebar, as data.

What a person changed about the tool list down the left of the window: the
names they gave tools and sections, sections of their own, the order of the
sections and of the tools in each, tools moved to another section, and tools
hidden.  Only the changes are kept (:class:`Layout`); :func:`arrange` lays
them over the app's own list, so

* everything is stored by id - a tool's :class:`~core.tools.ToolId` value or a
  custom tab's ``custom:...`` id, a built-in section's
  :class:`~core.tools.Category` name, ``section:...`` for the person's own -
  never by a translated name: a change of language loses nothing;
* a tool added in a later version appears in its own section, at the end of a
  section the person put in order; a tool that no longer exists is ignored.

The favourites (settings ``favourite_tabs``, the same list Home stars) are a
section pinned at the top.  The sidebar shows and edits all this
(shell/sidebar*.py); this file stays GUI-free.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Final, cast

from core import settings, tools

logger = logging.getLogger("crossfader.sidebar_layout")

#: the section that shows the favourites, always at the top
FAVOURITES: Final = "FAVOURITES"
#: the flagship tools above the search box (Timeline Editor, All-in-One Builder)
PINNED: Final = "PINNED"
#: the id of a section the person made starts with this
OWN_PREFIX: Final = "section:"
#: the longest name kept (a sidebar is narrow)
MAX_NAME: Final = 60
VERSION: Final = 1


@dataclass(frozen=True, slots=True)
class Layout:
    """What the person changed (an empty Layout is the app's own sidebar)."""

    names: Mapping[str, str] = field(default_factory=dict[str, str])  # tool -> its sidebar name
    section_names: Mapping[str, str] = field(default_factory=dict[str, str])  # section -> heading
    own_sections: tuple[str, ...] = ()  # the person's sections, in the order they were made
    section_order: tuple[str, ...] = ()  # the sections in the person's order (() = the app's)
    placed: Mapping[str, str] = field(default_factory=dict[str, str])  # tool -> section moved to
    orders: Mapping[str, tuple[str, ...]] = field(
        default_factory=dict[str, tuple[str, ...]]
    )  # section -> its tools in the person's order
    hidden: tuple[str, ...] = ()

    @property
    def changed(self) -> bool:
        return self != Layout()

    def to_json(self) -> dict[str, Any]:
        return {
            "version": VERSION,
            "names": dict(self.names),
            "section_names": dict(self.section_names),
            "own_sections": list(self.own_sections),
            "section_order": list(self.section_order),
            "placed": dict(self.placed),
            "orders": {k: list(v) for k, v in self.orders.items()},
            "hidden": list(self.hidden),
        }

    @classmethod
    def from_json(cls, raw: object) -> Layout:
        """Read what settings.json holds; anything unusable in it is left out."""
        data: Mapping[str, object] = (
            cast("Mapping[str, object]", raw) if isinstance(raw, Mapping) else {}
        )
        section_names = _names(data.get("section_names"))
        own = tuple(
            s
            for s in _ids(data.get("own_sections"))
            if s.startswith(OWN_PREFIX) and s in section_names
        )
        return cls(
            names=_names(data.get("names")),
            section_names=section_names,
            own_sections=own,
            section_order=_ids(data.get("section_order")),
            placed=_names(data.get("placed")),
            orders=_orders(data.get("orders")),
            hidden=_ids(data.get("hidden")),
        )


def _orders(raw: object) -> dict[str, tuple[str, ...]]:
    """A stored section -> tools map."""
    if not isinstance(raw, Mapping):
        return {}
    items = cast("Mapping[object, object]", raw).items()
    return {k: _ids(v) for k, v in items if isinstance(k, str)}


def _ids(raw: object) -> tuple[str, ...]:
    """A stored list of ids: its text entries, in order, without repeats."""
    if not isinstance(raw, list):
        return ()
    return tuple(dict.fromkeys(v for v in cast("list[object]", raw) if isinstance(v, str) and v))


def _names(raw: object) -> dict[str, str]:
    """A stored id -> name map: its text entries, names tidied."""
    if not isinstance(raw, Mapping):
        return {}
    out: dict[str, str] = {}
    for k, v in cast("Mapping[object, object]", raw).items():
        if isinstance(k, str) and isinstance(v, str) and tidy(v):
            out[k] = tidy(v)
    return out


def tidy(name: str) -> str:
    """A typed name as kept: one line, no spaces around it, not too long."""
    return " ".join(name.split())[:MAX_NAME]


# ── Laying the changes over the app's sidebar ────────────────────────────────
@dataclass(frozen=True, slots=True)
class Item:
    """A tool the sidebar lists, and the section it belongs to (a Category name)."""

    key: str
    home: str


@dataclass(frozen=True, slots=True)
class Section:
    id: str
    keys: tuple[str, ...]
    own: bool = False  # the person made it (so it can be deleted)


@dataclass(frozen=True, slots=True)
class Arranged:
    """The sidebar as it is shown, top to bottom."""

    pinned: tuple[str, ...]  # the flagship tools still shown above the search box
    favourites: tuple[str, ...]
    sections: tuple[Section, ...]
    hidden: tuple[str, ...]  # in the app's order

    def section(self, section_id: str) -> Section | None:
        if section_id == FAVOURITES:
            return Section(FAVOURITES, self.favourites)
        return next((s for s in self.sections if s.id == section_id), None)

    def section_of(self, key: str) -> str | None:
        """The section *key* is listed in (not counting the favourites)."""
        if key in self.pinned:
            return PINNED
        return next((s.id for s in self.sections if key in s.keys), None)

    @property
    def order(self) -> tuple[str, ...]:
        return tuple(s.id for s in self.sections)


def arrange(
    layout: Layout,
    items: Sequence[Item],
    *,
    sections: Sequence[str],
    pinned: Sequence[str] = (),
    favourites: Sequence[str] = (),
) -> Arranged:
    """The sidebar: the app's *sections* (in its order) holding *items* (in its
    order), with the person's *layout* laid over them."""
    hidden_set = set(layout.hidden)
    keys = [i.key for i in items]
    known = {*keys, *pinned}
    order = _section_order(layout, sections)
    members: dict[str, list[str]] = {sid: [] for sid in order}
    fallback = "CUSTOM" if "CUSTOM" in members else order[0]
    for item in items:
        if item.key in hidden_set or layout.placed.get(item.key) in members:
            continue
        members[item.home if item.home in members else fallback].append(item.key)
    for key, sid in layout.placed.items():  # moved: after the section's own, in the order moved
        if key in keys and key not in hidden_set and sid in members:
            members[sid].append(key)
    return Arranged(
        pinned=tuple(k for k in pinned if k not in hidden_set),
        favourites=tuple(
            k for k in dict.fromkeys(favourites) if k in known and k not in hidden_set
        ),
        sections=tuple(
            Section(
                sid, _in_order(members[sid], layout.orders.get(sid, ())), sid.startswith(OWN_PREFIX)
            )
            for sid in order
        ),
        hidden=tuple(k for k in [*pinned, *keys] if k in hidden_set),
    )


def _section_order(layout: Layout, sections: Sequence[str]) -> list[str]:
    """Every section, in the person's order; ones they never placed go last."""
    every = [*sections, *layout.own_sections]
    chosen = [s for s in dict.fromkeys(layout.section_order) if s in every]
    return chosen + [s for s in every if s not in chosen]


def _in_order(keys: Sequence[str], wanted: Sequence[str]) -> tuple[str, ...]:
    """*keys* in the *wanted* order; any not in it (new tools) keep theirs, after."""
    present = set(keys)
    first = [k for k in wanted if k in present]
    return (*first, *(k for k in keys if k not in first))


# ── Changes (each returns a new Layout) ───────────────────────────────────────
def rename_tool(layout: Layout, key: str, name: str) -> Layout:
    """*key*'s sidebar name; "" (or its own name, given as "") goes back to its own."""
    names = dict(layout.names)
    names.pop(key, None)
    if tidy(name):
        names[key] = tidy(name)
    return replace(layout, names=names)


def rename_section(layout: Layout, section_id: str, name: str) -> Layout:
    """A section's heading; "" goes back to the app's (a section of the person's
    own always keeps a name)."""
    if not tidy(name) and section_id in layout.own_sections:
        return layout
    names = dict(layout.section_names)
    names.pop(section_id, None)
    if tidy(name):
        names[section_id] = tidy(name)
    return replace(layout, section_names=names)


def new_section(layout: Layout, name: str) -> tuple[Layout, str]:
    """A section of the person's own (last in the list): the layout and its id."""
    section_id = OWN_PREFIX + uuid.uuid4().hex[:8]
    named = {**layout.section_names, section_id: tidy(name) or "?"}
    return (
        replace(layout, section_names=named, own_sections=(*layout.own_sections, section_id)),
        section_id,
    )


def delete_section(layout: Layout, section_id: str) -> Layout:
    """Remove a section the person made; its tools go back to their own sections."""
    if section_id not in layout.own_sections:
        return layout
    return replace(
        layout,
        section_names={k: v for k, v in layout.section_names.items() if k != section_id},
        own_sections=tuple(s for s in layout.own_sections if s != section_id),
        section_order=tuple(s for s in layout.section_order if s != section_id),
        placed={k: v for k, v in layout.placed.items() if v != section_id},
        orders={k: v for k, v in layout.orders.items() if k != section_id},
    )


def move_tool(layout: Layout, key: str, to: str, home: str) -> Layout:
    """Put *key* last in section *to* (*home* is the section it belongs to)."""
    placed = {k: v for k, v in layout.placed.items() if k != key}
    if to != home:
        placed[key] = to
    orders = {k: tuple(x for x in v if x != key) for k, v in layout.orders.items()}
    if to in orders:
        orders[to] = (*orders[to], key)
    return replace(layout, placed=placed, orders=orders)


def shift_tool(layout: Layout, section: Section, key: str, step: int) -> Layout:
    """Move *key* *step* places up (-) or down (+) in *section* (as it is shown)."""
    moved = shifted(section.keys, key, step)
    if moved == section.keys:
        return layout
    return replace(layout, orders={**layout.orders, section.id: moved})


def shift_section(layout: Layout, order: Sequence[str], section_id: str, step: int) -> Layout:
    """Move a section *step* places up or down (*order*: the sections as shown)."""
    moved = shifted(order, section_id, step)
    return layout if moved == tuple(order) else replace(layout, section_order=moved)


def shifted(keys: Sequence[str], key: str, step: int) -> tuple[str, ...]:
    """*keys* with *key* moved *step* places (kept within the list)."""
    out = list(keys)
    if key not in out:
        return tuple(out)
    at = out.index(key)
    out.insert(max(0, min(len(out) - 1, at + step)), out.pop(at))
    return tuple(out)


def hide(layout: Layout, key: str) -> Layout:
    return layout if key in layout.hidden else replace(layout, hidden=(*layout.hidden, key))


def show(layout: Layout, key: str) -> Layout:
    return replace(layout, hidden=tuple(k for k in layout.hidden if k != key))


def show_all(layout: Layout) -> Layout:
    return replace(layout, hidden=())


def forget_place(layout: Layout, key: str) -> Layout:
    """*key* back in the section it belongs to (its own section changed elsewhere)."""
    if key not in layout.placed:
        return layout
    return replace(layout, placed={k: v for k, v in layout.placed.items() if k != key})


# ── Kept in settings, and who is told ────────────────────────────────────────
_heard: list[Callable[[], object]] = []


def on_change(heard: Callable[[], object]) -> None:
    """Call *heard()* after the layout or the favourites change."""
    _heard.append(heard)


def off_change(heard: Callable[[], object]) -> None:
    """Stop calling *heard()* (its window closed)."""
    if heard in _heard:
        _heard.remove(heard)


def _tell() -> None:
    for heard in list(_heard):
        try:
            heard()
        except Exception:  # one listener's bug must not stop the others
            logger.exception("sidebar layout: a listener failed")


def load() -> Layout:
    return Layout.from_json(settings.SIDEBAR_LAYOUT.get())


def save(layout: Layout) -> None:
    settings.SIDEBAR_LAYOUT.set(layout.to_json())
    _tell()


def change(edit: Callable[[Layout], Layout]) -> Layout:
    """Load, *edit* and (when it changed anything) save the layout."""
    before = load()
    after = edit(before)
    if after != before:
        save(after)
    return after


def favourites() -> list[str]:
    """The starred tools (Home's stars too), as ids: names kept by older
    versions are read as the tool they name."""
    return _known(settings.FAVOURITE_TABS.get())


def _known(values: Iterable[str]) -> list[str]:
    out: list[str] = []
    for v in values:
        key = tools.parse(v) or v
        if key not in out:
            out.append(str(key))
    return out


def set_favourites(keys: Sequence[str]) -> None:
    settings.FAVOURITE_TABS.set(_known(keys))
    _tell()


def is_favourite(key: str) -> bool:
    return key in favourites()


def set_favourite(key: str, on: bool) -> None:
    """Star *key* (last in the favourites) or take its star away."""
    favs = [f for f in favourites() if f != key]
    set_favourites([*favs, key] if on else favs)


def shift_favourite(key: str, step: int) -> None:
    favs = favourites()
    moved = list(shifted(favs, key, step))
    if moved != favs:
        set_favourites(moved)


__all__ = [
    "FAVOURITES",
    "OWN_PREFIX",
    "PINNED",
    "Arranged",
    "Item",
    "Layout",
    "Section",
    "arrange",
    "change",
    "delete_section",
    "favourites",
    "forget_place",
    "hide",
    "is_favourite",
    "load",
    "move_tool",
    "new_section",
    "off_change",
    "on_change",
    "rename_section",
    "rename_tool",
    "save",
    "set_favourite",
    "set_favourites",
    "shift_favourite",
    "shift_section",
    "shift_tool",
    "shifted",
    "show",
    "show_all",
]
