"""gui/kit/reorder.py - the ⇅ beside a drop-down: its choices in the person's own
order, the top one chosen when the tool opens (core/dropdown_order.py keeps the
order, under the tool and the setting's name - as 1.4 did, so orders carry over).

The window calls :func:`attach` when it makes a tool's page: every Var on it learns
its order's name.  QML's ``Choice`` asks :class:`Orders` (``App.orders``) for the
choices in order, shows the ⇅ when the Var has a name, and opens the reorder box."""

from __future__ import annotations

import weakref
from typing import Any

from PySide6.QtCore import QObject, Signal, Slot

from core import dropdown_order as order
from gui.kit import capture
from gui.kit.var import Var


def attach(page: Any, tool: str) -> None:
    """Every Var on *page* learns its drop-down order's name (tool + setting)."""
    for name, var in capture.variables(page).items():
        var.order_key = order.key(tool, name)
        var.owner = weakref.ref(page)


class Orders(QObject):
    changed = Signal(str)  # the order's name

    @staticmethod
    def _key(var: Any) -> str:
        return str(getattr(var, "order_key", "")) if isinstance(var, Var) else ""

    @Slot(QObject, "QVariantList", result="QVariantList")
    def arranged(self, var: Any, values: list[Any]) -> list[Any]:
        """*values* (strings, as shown) in the order kept for *var* (as they are when none)."""
        if not all(isinstance(v, str) for v in values):
            return list(values)
        mine = getattr(var, "mine", None)
        if mine is not None:  # a preset drop-down: the person's own presets join it
            values = [*values, *mine.mine_for([str(v) for v in values])]
        key = self._key(var)
        if not key or len(values) < 2:
            return list(values)
        kept = order.saved(key)
        return order.ordered([str(v) for v in values], kept, own="★ ") if kept else list(values)

    @Slot(QObject, "QVariantList", result=str)
    def top(self, var: Any, values: list[Any]) -> str:
        """The choice to start with: the top of a kept order ("" when there's none, or
        the page's settings were put back from a preset, a job or a recipe)."""
        key = self._key(var)
        if not key or not order.saved(key):
            return ""
        owner = getattr(var, "owner", None)
        page = owner() if callable(owner) else None
        if page is not None and capture.was_restored(page):
            return ""
        arranged = self.arranged(var, values)
        return str(arranged[0]) if arranged else ""

    @Slot(QObject, result=bool)
    def reorderable(self, var: Any) -> bool:
        return bool(self._key(var))

    @Slot(QObject, "QVariantList", "QVariantList")
    def save(self, var: Any, chosen: list[Any], values: list[Any]) -> None:
        """Keep *chosen* (the choices as shown, in the person's order)."""
        key = self._key(var)
        if not key:
            return
        default = order.identities([str(v) for v in values])
        ids = dict(zip([str(v) for v in values], default, strict=False))
        order.save(key, [ids.get(str(c), str(c)) for c in chosen], default)
        self.changed.emit(key)

    @Slot(QObject)
    def forget(self, var: Any) -> None:
        key = self._key(var)
        if key:
            order.forget(key)
            self.changed.emit(key)
