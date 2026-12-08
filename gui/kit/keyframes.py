"""gui/kit/keyframes.py - the "Move it with keyframes" box shared by Image
Watermark, Picture-in-Picture, the text Watermarker and the Timeline Editor
(core/keyframes.py turns the keys into FFmpeg or libass motion).

A table of keyframes (time, where, how big, turned, see-through); the fields
under it edit the chosen one; "+ Add here" adds one at the preview's moment,
starting from wherever the motion has it at that time.  QML:
``KeyframePanel { keys: page.parts.keys }``.  Settings keep 1.4's names
(``<part>.on_var``, ``<part>.ease_var``, ``<part>.vars[t]``...).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, NamedTuple

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import keyframes as kf
from core.i18n import Labels, t_or
from gui.kit.var import BooleanVar, StringVar

EASE_LABELS = Labels(
    "keyframes.eases", {"smooth": "Smooth (ease in and out)", "linear": "Even speed"}
)


class NumberField(NamedTuple):
    attr: str
    label: str
    lo: float
    hi: float


FIELDS = (
    NumberField("t", "Time (s):", 0.0, 36000.0),
    NumberField("x", t_or("keyframes.across", "Across (%):"), -50.0, 150.0),
    NumberField("y", t_or("keyframes.down", "Down (%):"), -50.0, 150.0),
    NumberField("scale", t_or("keyframes.size", "Size (%):"), 1.0, 1000.0),
    NumberField("angle", t_or("keyframes.turn", "Turn (°):"), -3600.0, 3600.0),
    NumberField("opacity", t_or("keyframes.opacity", "Opacity (%):"), 0.0, 100.0),
)


class KeyframePanel(QObject):
    """*here()*: the time the page's preview shows; *start()*: where the overlay is
    without keyframes (a Key at 0 s), so the first keys begin from it;
    *on_change()* after every edit."""

    page_part = True
    changed = Signal()

    def __init__(
        self,
        *,
        here: Callable[[], float],
        start: Callable[[], kf.Key],
        on_change: Callable[[], object],
    ) -> None:
        super().__init__()
        self._here, self._start, self._on_change = here, start, on_change
        self.on_var = BooleanVar(False)
        self.ease_var = StringVar(EASE_LABELS["smooth"])
        self.vars: dict[str, StringVar] = {f.attr: StringVar() for f in FIELDS}
        self.key_list: list[kf.Key] = []
        self._chosen = -1
        self.on_var.trace_add("write", lambda *_: self._toggled())
        self.ease_var.trace_add("write", lambda *_: self._on_change())

    # ── Python (as 1.4's panel) ──────────────────────────────────────────────
    @property
    def active(self) -> bool:
        return bool(self.on_var.get()) and len(self.key_list) > 0

    @property
    def ease(self) -> str:
        return EASE_LABELS.code_of(self.ease_var.get(), "smooth")

    def _toggled(self) -> None:
        if self.on_var.get() and not self.key_list:  # start from where the overlay is now
            self.key_list = [self._start()]
            self._fill(select=0)
        self.changed.emit()
        self._on_change()

    def _fill(self, select: int | None = None) -> None:
        self.key_list = kf.ordered(self.key_list)
        if select is not None and self.key_list:
            self._chosen = max(0, min(select, len(self.key_list) - 1))
            self._selected()
        elif not self.key_list:
            self._chosen = -1
        self.changed.emit()

    def _selected(self) -> None:
        if not 0 <= self._chosen < len(self.key_list):
            return
        k = self.key_list[self._chosen]
        for attr, var in self.vars.items():
            v = getattr(k, attr) * (100 if attr == "opacity" else 1)
            var.set(f"{v:g}")

    @Slot()
    def add_here(self, at: float | None = None) -> kf.Key:
        """A key at *at* (the preview's time), where the motion has it then."""
        at = self._here() if at is None else at
        if self.key_list:
            vals = {a: kf.value_at(self.key_list, a, at, self.ease) for a in kf.ATTRS}
            key = kf.Key(at, **vals)
        else:
            key = kf.Key(at, **{a: getattr(self._start(), a) for a in kf.ATTRS})
        self.key_list = [k for k in self.key_list if abs(k.t - at) > 1e-3] + [key]
        self._fill(select=kf.ordered(self.key_list).index(key))
        self._on_change()
        return key

    @Slot()
    def remove(self) -> None:
        i = self._chosen
        if not 0 <= i < len(self.key_list) or len(self.key_list) <= 1:
            return
        del self.key_list[i]
        self._fill(select=i)
        self._on_change()

    @Slot()
    def apply(self) -> None:
        """The fields' values into the chosen key."""
        i = self._chosen
        if not 0 <= i < len(self.key_list):
            return
        vals: dict[str, float] = {}
        for attr, _label, lo, hi in FIELDS:
            try:
                v = float(str(self.vars[attr].get()).replace(",", "."))
            except ValueError:
                return
            v = min(max(v, lo), hi)
            vals[attr] = v / 100 if attr == "opacity" else v
        new = kf.Key(**vals)
        if new == self.key_list[i]:
            return
        self.key_list[i] = new
        self._fill(select=kf.ordered(self.key_list).index(new))
        self._on_change()

    def set_keys(self, keys: list[kf.Key], *, notify: bool = True) -> None:
        """Every key replaced (and keyframes switched on); *notify*: tell the page."""
        self.key_list = kf.ordered(keys)
        self.on_var.set(True)
        self._fill(select=0)
        if notify:
            self._on_change()

    # ── QML ──────────────────────────────────────────────────────────────────
    def _g_rows(self) -> list[dict[str, Any]]:
        return [
            {
                "t": f"{k.t:g}",
                "x": f"{k.x:g}",
                "y": f"{k.y:g}",
                "scale": f"{k.scale:g}",
                "angle": f"{k.angle:g}",
                "opacity": f"{round(k.opacity * 100):g}",
            }
            for k in self.key_list
        ]

    def _g_chosen(self) -> int:
        return self._chosen

    def _g_fields(self) -> list[dict[str, Any]]:
        from gui.bridge import tidy

        return [
            {
                "attr": f.attr,
                "label": tidy(t_or(f"keyframes.{f.attr}", f.label)),
                "var": self.vars[f.attr],
            }
            for f in FIELDS
        ]

    def _g_eases(self) -> list[str]:
        return list(EASE_LABELS.values())

    def _g_on(self) -> QObject:
        return self.on_var

    def _g_ease(self) -> QObject:
        return self.ease_var

    rows = Property("QVariantList", _g_rows, notify=changed)  # type: ignore[assignment]
    chosen = Property(int, _g_chosen, notify=changed)  # type: ignore[assignment]
    fields = Property("QVariantList", _g_fields, constant=True)  # type: ignore[assignment]
    eases = Property("QVariantList", _g_eases, constant=True)  # type: ignore[assignment]
    onVar = Property(QObject, _g_on, constant=True)  # type: ignore[assignment]
    easeVar = Property(QObject, _g_ease, constant=True)  # type: ignore[assignment]

    @Slot(int)
    def choose(self, index: int) -> None:
        if 0 <= index < len(self.key_list):
            self._chosen = index
            self._selected()
            self.changed.emit()
