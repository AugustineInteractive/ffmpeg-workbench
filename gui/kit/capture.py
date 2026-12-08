"""gui/kit/capture.py - read and set a tool page's settings, whole.

A page's settings are every :class:`~gui.kit.var.Var` on it (and on the parts it
is made of), by attribute path (``mode_var``, ``encoder._codec_var``,
``audio_row.var``), plus whatever a page keeps elsewhere and hands over through
``step_state()`` / ``set_step_state()``.  The names are the ones the 1.4 (Tk)
pages had, so presets, job files (.ffwjob) and Builder recipes saved by 1.4 load
in 1.5 unchanged; a setting a page has since renamed is found through the page's
``RECIPE_KEYS`` ({old path: new path})."""

from __future__ import annotations

import logging
import weakref
from collections.abc import Collection, Iterator, Mapping, Sequence
from typing import Any, cast

from gui.kit.var import Var

logger = logging.getLogger("crossfader.settings")

#: attributes never walked: the page's own maps of its Vars (they'd be found twice)
_SKIP = frozenset(
    {"_shell", "_vars", "_parts", "_var_names", "_active_tasks", "last_task", "my_presets"}
)


def _variables(
    obj: object, prefix: str, depth: int, seen: set[int]
) -> Iterator[tuple[str, Var[Any]]]:
    if id(obj) in seen:
        return
    seen.add(id(obj))
    try:
        attrs = list(vars(obj).items())
    except TypeError:
        return
    for attr, value in attrs:
        if attr in _SKIP or attr.startswith("__"):
            continue
        path = f"{prefix}{attr}"
        if isinstance(value, Var):
            yield path, value
        elif isinstance(value, (list, tuple)):
            for i, item in enumerate(cast("Sequence[object]", value)):
                if isinstance(item, Var):
                    yield f"{path}[{i}]", item
        elif isinstance(value, dict):
            for key, item in cast("dict[object, object]", value).items():
                if isinstance(key, str) and isinstance(item, Var):
                    yield f"{path}[{key}]", item
        elif depth > 0 and type(value).__module__.startswith("gui.") and hasattr(value, "__dict__"):
            yield from _variables(value, path + ".", depth - 1, seen)


def variables(page: object) -> dict[str, Var[Any]]:
    """Every Var on *page* and its parts, by the name a recipe saves it under."""
    found = dict(_variables(page, "", 3, set()))
    renamed: Mapping[str, str] = getattr(type(page), "RECIPE_KEYS", {})
    return {renamed.get(path, path): var for path, var in found.items()}


def value_of(_page: object, var: Var[Any]) -> Any:
    return var.get()


def snapshot(page: object, skip: Collection[str] = ()) -> dict[str, Any]:
    """*page*'s settings now (JSON-friendly): {"vars": {...}, "extra": {...}}."""
    values = {k: v.get() for k, v in variables(page).items() if k not in skip}
    extra: dict[str, Any] = {}
    getter = getattr(page, "step_state", None)
    if callable(getter):
        raw: object = getter()
        if isinstance(raw, dict):
            extra = cast("dict[str, Any]", raw)
    return {
        "vars": {k: v for k, v in values.items() if isinstance(v, (str, int, float))},
        "extra": extra,
    }


#: pages whose settings were put back since they were made (a preset, a job file,
#: a Builder step): what they show is the person's, not the tool's start
_RESTORED: weakref.WeakSet[Any] = weakref.WeakSet()


def was_restored(page: object) -> bool:
    return page in _RESTORED


def restore(page: object, state: Mapping[str, Any], skip: Collection[str] = ()) -> int:
    """Put *state* (from :func:`snapshot`) back; how many settings changed.  Names
    the page no longer has are passed over."""
    _RESTORED.add(page)
    found = variables(page)
    wanted: dict[str, Any] = dict(cast("Mapping[str, Any]", state.get("vars", {})))
    changed: set[str] = set()
    for _round in range(2):  # a setting's trace can change another: set twice
        for k, value in wanted.items():
            var = found.get(k)
            if var is None or k in skip:
                continue
            if str(var.get()) != str(value):
                try:
                    var.set(value)
                    changed.add(k)
                except (TypeError, ValueError):
                    logger.debug("restore: %s can't take %r", k, value)
    setter = getattr(page, "set_step_state", None)
    if callable(setter) and state.get("extra") is not None:
        try:
            setter(state["extra"])
        except Exception:  # the tool's own bug: logged, the other settings stay set
            logger.exception("%s: set_step_state failed", type(page).__name__)
    return len(changed)
