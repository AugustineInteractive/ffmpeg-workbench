"""gui/kit/var.py - a value the page's Python and its QML both see.

A tool page keeps its settings in :class:`Var` objects, much as the Tk pages kept
them in ``tk.StringVar`` and friends: ``get()``, ``set()`` and ``trace_add()``
work the same, so a page's logic ports almost line for line.  QML binds to
``value``:

    # Python                                   // QML
    self.crf_var = IntVar(23)                  Wb.Slider { variable: page.vars.crf_var }
    self.crf_var.trace_add("write", redo)      // shows and edits page.vars.crf_var.value

Setting a Var from a worker thread is handed to the GUI thread (core.ui), so a
binding never runs off it.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from typing import Any, Generic, TypeVar

from PySide6.QtCore import Property, QObject, Signal

from core import ui

T = TypeVar("T")
Trace = Callable[[str, str, str], object]

_names = itertools.count()


class Var(QObject, Generic[T]):
    """One setting: a value, told to QML and to whoever traces it when it changes."""

    changed = Signal()

    def __init__(self, value: Any = None, name: str = "") -> None:
        super().__init__()
        self._name = name or f"VAR{next(_names)}"
        self._value: Any = self._coerce(value if value is not None else self._empty())
        self._traces: dict[str, Trace] = {}
        self._trace_ids = itertools.count()
        #: the name its drop-down's order is kept under (gui/kit/reorder.py); "" for none
        self.order_key = ""
        self.owner: Any = None
        #: a preset drop-down's "★ My presets" (gui/kit/my_presets.py), when it has one
        self.mine: Any = None

    # ── what a subclass decides ─────────────────────────────────────────────
    def _empty(self) -> Any:
        return ""

    def _coerce(self, value: Any) -> Any:
        return value

    # ── tk.Variable's API ─────────────────────────────────────────────────────
    def get(self) -> T:
        return self._value

    def set(self, value: Any) -> None:
        if not ui.on_main_thread():
            ui.call_soon(self.set, value)
            return
        new = self._coerce(value)
        if new == self._value and type(new) is type(self._value):
            return
        self._value = new
        self.changed.emit()
        for trace in list(self._traces.values()):
            trace(self._name, "", "write")

    def trace_add(self, mode: str, callback: Trace) -> str:
        """Call *callback(name, index, mode)* after every change (mode "write")."""
        if mode not in ("write", ("write",), ["write"]):
            raise ValueError(f"only 'write' traces are supported, not {mode!r}")
        key = f"{self._name}#trace{next(self._trace_ids)}"
        self._traces[key] = callback
        return key

    def trace_remove(self, _mode: str, key: str) -> None:
        self._traces.pop(key, None)

    def __str__(self) -> str:
        return self._name

    # ── what QML sees ─────────────────────────────────────────────────────────
    def _qml_get(self) -> Any:
        return self._value

    def _qml_set(self, value: Any) -> None:
        try:
            self.set(value)
        except (TypeError, ValueError):
            self.changed.emit()  # refused: the control shows the value it had

    value = Property("QVariant", _qml_get, _qml_set, notify=changed)  # type: ignore[assignment]


class StringVar(Var[str]):
    def _coerce(self, value: Any) -> str:
        return "" if value is None else str(value)


class IntVar(Var[int]):
    def _empty(self) -> int:
        return 0

    def _coerce(self, value: Any) -> int:
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, float):
            return round(value)
        return int(str(value).strip() or 0)


class DoubleVar(Var[float]):
    def _empty(self) -> float:
        return 0.0

    def _coerce(self, value: Any) -> float:
        return (
            float(str(value).strip() or 0) if not isinstance(value, (int, float)) else float(value)
        )


class BooleanVar(Var[bool]):
    def _empty(self) -> bool:
        return False

    def _coerce(self, value: Any) -> bool:
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on")
        return bool(value)
