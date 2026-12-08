"""
tabs/kit/settings_capture.py - read and set a tool page's settings, whole.

A page's settings are every Tk variable on it (and on the parts it is made
of), by name, plus whatever a page keeps elsewhere and hands over through
``step_state()`` / ``set_step_state()``.  The All-in-One Builder keeps a
tool's step this way, and people's own presets and job files
(core/user_presets.py) use the same format, so one saved today still loads
when a page later moves a setting into a part (its ``RECIPE_KEYS`` maps the
old name).
"""

from __future__ import annotations

import contextlib
import logging
import tkinter as tk
import weakref
from collections.abc import Collection, Iterator, Mapping, Sequence
from typing import Any, cast

from tabs.kit.tktyped import raw_value

logger = logging.getLogger("crossfader.settings")

#: Attributes never walked when looking for a page's settings.
_SKIP = frozenset({"master", "tk", "children", "_w", "widgetName", "_name", "_tclCommands"})


def _variables(
    obj: object, prefix: str, depth: int, seen: set[int]
) -> Iterator[tuple[str, tk.Variable]]:
    if id(obj) in seen:
        return
    seen.add(id(obj))
    for attr, value in list(vars(obj).items()):
        if attr in _SKIP or attr.startswith("__"):
            continue
        path = f"{prefix}{attr}"
        if isinstance(value, tk.Variable):
            yield path, value
        elif isinstance(value, (list, tuple)):
            for i, item in enumerate(cast("Sequence[object]", value)):
                if isinstance(item, tk.Variable):
                    yield f"{path}[{i}]", item
        elif isinstance(value, dict):
            for key, item in cast("dict[object, object]", value).items():
                if isinstance(key, str) and isinstance(item, tk.Variable):
                    yield f"{path}[{key}]", item
        elif (
            depth > 0 and type(value).__module__.startswith("tabs.") and hasattr(value, "__dict__")
        ):
            yield from _variables(value, path + ".", depth - 1, seen)


def variables(tab: object) -> dict[str, tk.Variable]:
    """Every Tk variable on *tab* and its own widgets, by the name a recipe saves it
    under: its attribute path, or - for a setting a page has since moved into one of
    its panels - the name its *RECIPE_KEYS* gives (so recipes saved before still load)."""
    found = dict(_variables(tab, "", 3, set()))
    renamed: Mapping[str, str] = getattr(type(tab), "RECIPE_KEYS", {})
    return {renamed.get(path, path): var for path, var in found.items()}


def value_of(tab: tk.Misc, var: tk.Variable) -> Any:
    try:
        return raw_value(tab, var)
    except tk.TclError:
        return ""


def snapshot(tab: tk.Misc, skip: Collection[str] = ()) -> dict[str, Any]:
    """*tab*'s settings now (JSON-friendly): {"vars": {...}, "extra": {...}}."""
    values = {k: value_of(tab, v) for k, v in variables(tab).items() if k not in skip}
    extra: dict[str, Any] = {}
    getter = getattr(tab, "step_state", None)
    if callable(getter):
        raw: object = getter()
        if isinstance(raw, dict):
            extra = cast("dict[str, Any]", raw)
    return {
        "vars": {k: v for k, v in values.items() if isinstance(v, (str, int, float))},
        "extra": extra,
    }


#: Pages whose settings were put back since they were built (a preset, a job file,
#: a Builder step): what they show then is the person's, not the tool's start.
_RESTORED: weakref.WeakSet[tk.Misc] = weakref.WeakSet()


def was_restored(tab: tk.Misc) -> bool:
    """True once :func:`restore` has put settings back on *tab*."""
    return tab in _RESTORED


def restore(tab: tk.Misc, state: Mapping[str, Any], skip: Collection[str] = ()) -> int:
    """Put the settings *state* (from :func:`snapshot`) back; the number of settings
    that changed.  Names *tab* no longer has are passed over."""
    _RESTORED.add(tab)
    found = variables(tab)
    wanted: dict[str, Any] = dict(cast("Mapping[str, Any]", state.get("vars", {})))
    changed: set[str] = set()
    for _round in range(2):  # a setting's trace can change another: set twice
        for k, value in wanted.items():
            var = found.get(k)
            if var is None or k in skip:
                continue
            if str(value_of(tab, var)) != str(value):
                with contextlib.suppress(tk.TclError):
                    tab.setvar(str(var), value)
                    changed.add(k)
    setter = getattr(tab, "set_step_state", None)
    if callable(setter) and state.get("extra") is not None:
        try:
            setter(state["extra"])
        except Exception:  # the tool's own bug: logged, the other settings stay set
            logger.exception("%s: set_step_state failed", type(tab).__name__)
    return len(changed)
