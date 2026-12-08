"""
core/dropdown_order.py - the order a person put a drop-down's choices in.

Any read-only drop-down on a tool page can be put in the person's own order
(the ⇅ beside it); the entry at the top is the one the tool starts with.  The
order is kept in ``dropdown_order.json`` in the settings folder, under the
tool's id and the setting the drop-down shows (``downsizer/target_var``), as
a list of the choices' *identities*, never their translated labels, so it
survives a change of language:

* a drop-down filled from a :class:`core.i18n.Labels` / ``Choices`` table is
  kept by the table's codes (``discord_10``);
* any other drop-down by each entry's English (looked up in the language
  files: "Auto (use GPU if available)"), or the text itself where it isn't
  translated (``libx264``, ``1920x1080``, a person's own preset's name).

When the app later gains a choice the order doesn't know, it goes where it
stands in the tool's own order (straight after the entry it follows there);
a choice the app no longer has is passed over.

This file stays GUI-free; tabs/kit/reorder.py is the ⇅ and its dialog.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Mapping, Sequence
from typing import Any, Final, cast

from core import i18n, paths

logger = logging.getLogger("crossfader.dropdown_order")

FILE_NAME: Final = "dropdown_order.json"
VERSION: Final = 1


def key(tool: str, setting: str) -> str:
    """What one drop-down's order is kept under: its tool and its setting's name."""
    return f"{tool}/{setting}"


# ── deciding the order ───────────────────────────────────────────────────────


def arrange(default: Sequence[str], saved: Sequence[str]) -> list[str]:
    """*default* (a drop-down's identities, in the tool's own order) put in the
    *saved* order.  Identities *saved* has that *default* lacks are passed over;
    ones it doesn't know go straight after the entry they follow in *default*
    (one that comes first there goes second, so the person's top choice stays)."""
    present = set(default)
    out: list[str] = []
    for item in saved:
        if item in present and item not in out:
            out.append(item)
    if not out:
        return list(dict.fromkeys(default))
    for i, item in enumerate(default):
        if item in out:
            continue
        at = 1 if i == 0 else out.index(default[i - 1]) + 1
        out.insert(at, item)
    return out


def _tables(values: Sequence[str]) -> list[dict[str, str]]:
    """The label tables that every one of *values* comes from (label -> code), the
    closest fit first (fewest other entries, then by the table's name)."""
    if not values:
        return []
    found: list[tuple[int, str, dict[str, str]]] = []
    for table in i18n.ALL_LABELS:
        codes: dict[str, str] = table.shown_codes()
        if all(v in codes for v in values):
            found.append((len(cast("Sequence[object]", table.english)), str(table.prefix), codes))
    found.sort(key=lambda f: (f[0], f[1]))
    return [codes for _n, _p, codes in found]


def _names(values: Sequence[str], own: str) -> list[tuple[str, ...]]:
    """Each of *values*' identities: the one kept first, then others it is also known
    by (its code in other tables that fit, its English), so an order kept while
    another table happened to be loaded still finds it."""
    table_part = [v for v in values if not (own and v.startswith(own))]
    tables = _tables(table_part)
    out: list[tuple[str, ...]] = []
    for v in values:
        if own and v.startswith(own):
            out.append((v,))
            continue
        english = i18n.english_of(v)
        names = [codes[v] for codes in tables]
        out.append(tuple(dict.fromkeys([*names, english])))
    return out


def _unique(first: Sequence[str]) -> list[str]:
    """*first* with a repeat marked by its place (``Auto#2``): one identity each."""
    seen: dict[str, int] = {}
    out: list[str] = []
    for name in first:
        seen[name] = seen.get(name, 0) + 1
        out.append(name if seen[name] == 1 else f"{name}#{seen[name]}")
    return out


def identities(values: Sequence[str], own: str = "") -> list[str]:
    """What *values* (a drop-down's choices, as shown now) are kept as.  Entries
    starting with *own* (the person's own presets, ``"★ "``) are kept as they are."""
    return _unique([names[0] for names in _names(values, own)])


def ordered(values: Sequence[str], saved: Sequence[str], own: str = "") -> list[str]:
    """*values* (as shown now, in the tool's own order) in the *saved* order."""
    names = _names(values, own)
    ids = _unique([n[0] for n in names])
    alias: dict[str, str] = {}
    for kept, known in reversed(list(zip(ids, names, strict=True))):
        for name in known[1:]:  # what an entry is also known by...
            alias[name] = kept
    alias.update({kept: kept for kept in ids})  # ...never hides what another is kept as
    wanted = [alias.get(s, s) for s in saved]
    by_id = dict(zip(ids, values, strict=True))
    return [by_id[i] for i in arrange(ids, wanted)]


# ── keeping it ───────────────────────────────────────────────────────────────


def store_path() -> str:
    return os.path.join(paths.config_dir(), FILE_NAME)


def _read(path: str) -> dict[str, list[str]]:
    try:
        with open(path, encoding="utf-8") as fh:
            data: Any = json.load(fh)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        logger.warning("drop-down order: %s could not be read: %s", path, exc)
        return {}
    orders: Any = cast("dict[str, Any]", data).get("orders", {}) if isinstance(data, dict) else {}
    if not isinstance(orders, dict):
        return {}
    out: dict[str, list[str]] = {}
    for k, items in cast("dict[object, object]", orders).items():
        if isinstance(k, str) and isinstance(items, list):
            kept = [i for i in cast("list[object]", items) if isinstance(i, str)]
            if kept:
                out[k] = kept
    return out


def _write(store: Mapping[str, Sequence[str]], path: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(
            {"version": VERSION, "orders": {k: list(v) for k, v in store.items() if v}},
            fh,
            ensure_ascii=False,
            indent=1,
        )
    os.replace(tmp, path)


def saved(name: str, path: str | None = None) -> list[str]:
    """The order kept for the drop-down *name* (see :func:`key`); empty when none."""
    return list(_read(path or store_path()).get(name, []))


def save(name: str, order: Sequence[str], default: Sequence[str], path: str | None = None) -> None:
    """Keep *order* (identities) for the drop-down *name*; an order that is the
    tool's own (*default*) is forgotten instead, so the tool starts as it always did."""
    path = path or store_path()
    store = _read(path)
    if list(order) == list(default) or not order:
        if store.pop(name, None) is None:
            return
    else:
        store[name] = list(order)
    _write(store, path)


def forget(name: str, path: str | None = None) -> None:
    """Back to the tool's own order for the drop-down *name*."""
    path = path or store_path()
    store = _read(path)
    if store.pop(name, None) is not None:
        _write(store, path)
