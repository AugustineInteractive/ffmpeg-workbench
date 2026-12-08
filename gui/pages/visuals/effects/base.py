"""gui/pages/visuals/effects/base.py - one of the Special Effects page's own
effects (the six groups that came before the effect labs): its source and
output, its settings, and what the QML needs to draw them.

An effect describes its settings as a list of fields (:func:`spin`, :func:`text`
...); the QML draws any list of fields, so each effect is only its settings and
its render."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Property, QObject, Slot

from gui.bridge import tidy
from gui.kit.page import FileBox, SaveBox
from gui.kit.time_fields import Moment, seconds_text
from gui.kit.var import Var

if TYPE_CHECKING:
    from gui.pages.visuals.effects.host import EffectsHost

Field = dict[str, Any]


def spin(label: str, var: Var[Any], lo: float, hi: float, step: float = 0.5) -> Field:
    """A number, with − and + stepping it by *step* between *lo* and *hi*."""
    return {"kind": "spin", "label": label, "var": var, "lo": lo, "hi": hi, "step": step}


def moment(label: str, at: Moment) -> Field:
    """A time in the source (a frame picker beside it)."""
    return {"kind": "time", "label": label, "moment": at}


def text(label: str, var: Var[Any], hint: str = "", wide: bool = True) -> Field:
    return {"kind": "text", "label": label, "var": var, "hint": hint, "wide": wide}


def combo(label: str, var: Var[Any], choices: list[str]) -> Field:
    return {"kind": "combo", "label": label, "var": var, "choices": choices}


def check(label: str, var: Var[Any]) -> Field:
    return {"kind": "check", "label": label, "var": var}


def colour(label: str, var: Var[Any]) -> Field:
    """A colour typed as hex (with a swatch to pick it)."""
    return {"kind": "colour", "label": label, "var": var}


def radio(label: str, var: Var[Any], options: list[tuple[str, str]], extra: Var[Any]) -> Field:
    """One of *options* (value, text); the last one takes what's typed in *extra*."""
    return {
        "kind": "radio",
        "label": label,
        "var": var,
        "options": [{"value": v, "text": s} for v, s in options],
        "extra": extra,
    }


def crf(var: Var[Any], label: str = "CRF:") -> Field:
    return spin(label, var, 12, 30, 1)


class Effect(QObject):
    """One effect: its name in the browser (*name*), its *title* and what it does
    (*hint*), the source and the output (named with *suffix*), the text on its
    button (*button*); a subclass adds its settings (``fields``) and ``render``."""

    #: the effect's id (the browser's, and Surprise me's)
    key = ""

    def __init__(
        self, tab: EffectsHost, name: str, title: str, hint: str, suffix: str, button: str
    ) -> None:
        super().__init__()
        self.tab = tab
        self._names = (name, title, hint, button)
        self.src_row = FileBox(on_change=self._source_chosen)
        self.out_row = SaveBox(
            suggest=lambda: os.path.splitext(self.src_row.path)[0] + suffix + ".mp4"
        )
        self.src, self.out = self.src_row.var, self.out_row.var
        self._suffix = suffix
        tab.sources.append(self.src)

    def time_box(self, value: str) -> Moment:
        """A time box (with the frame picker) on this effect's source."""
        return Moment(value, source=lambda: self.src.get().strip(), fmt=seconds_text)

    def fields(self) -> list[Field]:
        return []

    def render(self) -> None:
        raise NotImplementedError

    @property
    def name(self) -> str:
        return tidy(self._names[0].strip())

    @property
    def words(self) -> str:
        """What the browser's search looks through."""
        return " ".join((self.name, *self._names[1:3]))

    def _source_chosen(self, src: str) -> None:
        """Name the output after a new source, unless one is already chosen; the
        other effects get the same video."""
        if not self.out.get():
            self.out.set(os.path.splitext(src)[0] + self._suffix + ".mp4")
        self.tab.source_chosen(src)

    # QML ────────────────────────────────────────────────────────────────────
    def _g_title(self) -> str:
        return tidy(self._names[1])

    def _g_hint(self) -> str:
        return self._names[2]

    def _g_button(self) -> str:
        return tidy(self._names[3])

    def _g_fields(self) -> list[Field]:
        return [{**f, "label": tidy(f["label"])} for f in self.fields()]

    def _g_src(self) -> QObject:
        return self.src_row

    def _g_out(self) -> QObject:
        return self.out_row

    heading = Property(str, _g_title, constant=True)  # type: ignore[assignment]
    about = Property(str, _g_hint, constant=True)  # type: ignore[assignment]
    buttonText = Property(str, _g_button, constant=True)  # type: ignore[assignment]
    form = Property("QVariantList", _g_fields, constant=True)  # type: ignore[assignment]
    source = Property(QObject, _g_src, constant=True)  # type: ignore[assignment]
    output = Property(QObject, _g_out, constant=True)  # type: ignore[assignment]

    @Slot()
    def run(self) -> None:
        self.render()

