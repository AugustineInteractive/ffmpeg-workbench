"""gui/kit/widgets.py - small typed parts the pages share.

:class:`ChoiceBox` - a drop-down whose value is an enum member, whatever its
label says (in any language).  QML: ``Choice { variable: page.parts.box.text;
model: page.parts.box.labels }``.  The text shown is kept as ``<name>._text``,
the name 1.4 saved it under.

:class:`ColourBox` - a colour the person picks (QML: ``ColourButton { colour:
page.parts.tint }``); ``colour`` is '#RRGGBB', ``rgb`` the same without '#'."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from enum import Enum
from typing import Generic, TypeVar

from PySide6.QtCore import Property, QObject, Signal, Slot

from gui.kit.var import StringVar

E = TypeVar("E", bound=Enum)


class ChoiceBox(QObject, Generic[E]):
    page_part = True
    labelsChanged = Signal()

    def __init__(
        self, labels: Mapping[E, str], value: E, *, on_change: Callable[[E], object] | None = None
    ) -> None:
        super().__init__()
        if not labels:
            raise ValueError("a ChoiceBox needs at least one choice")
        self._labels: dict[E, str] = dict(labels)
        self._by_label: dict[str, E] = {text: member for member, text in self._labels.items()}
        if len(self._by_label) != len(self._labels):
            raise ValueError("two choices share a label")
        self._text = StringVar(self._labels[value])
        if on_change is not None:
            self._text.trace_add("write", lambda *_: on_change(self.value))

    @property
    def value(self) -> E:
        return self._by_label.get(self._text.get(), next(iter(self._labels)))

    @value.setter
    def value(self, member: E) -> None:
        self._text.set(self._labels[member])

    @property
    def choices(self) -> tuple[E, ...]:
        return tuple(self._labels)

    def relabel(self, member: E, text: str) -> None:
        """Show *member* as *text* from now on ("Source (yuv420p10le)"); the choice stays."""
        if self._by_label.get(text, member) is not member:
            raise ValueError("two choices share a label")
        chosen = self.value
        del self._by_label[self._labels[member]]
        self._labels[member] = text
        self._by_label[text] = member
        self.labelsChanged.emit()
        self.value = chosen

    def _g_text(self) -> QObject:
        return self._text

    def _g_labels(self) -> list[str]:
        return list(self._labels.values())

    text = Property(QObject, _g_text, constant=True)  # type: ignore[assignment]
    labels = Property("QVariantList", _g_labels, notify=labelsChanged)  # type: ignore[assignment]


def normal_colour(colour: str) -> str:
    """'#RRGGBB' (upper case) from '#rrggbb', 'RRGGBB' or '#RGB'."""
    c = colour.strip().lstrip("#").upper()
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6 or any(ch not in "0123456789ABCDEF" for ch in c):
        raise ValueError(f"not a colour: {colour!r}")
    return "#" + c


class ColourBox(QObject):
    page_part = True
    changed = Signal()

    def __init__(
        self, colour: str = "#FFFFFF", *, on_change: Callable[[str], object] | None = None
    ) -> None:
        super().__init__()
        self._colour = normal_colour(colour)
        self._on_change = on_change

    @property
    def colour(self) -> str:
        return self._colour

    @property
    def rgb(self) -> str:
        return self._colour[1:]

    def set(self, colour: str) -> None:
        """Show *colour* (no on_change: the caller already knows)."""
        self._colour = normal_colour(colour)
        self.changed.emit()

    def _g_colour(self) -> str:
        return self._colour

    value = Property(str, _g_colour, notify=changed)  # type: ignore[assignment]

    @Slot(str)
    def pick(self, colour: str) -> None:
        """The person chose *colour*."""
        self.set(colour)
        if self._on_change is not None:
            self._on_change(self._colour)


T = TypeVar("T")


def pick_other(options: list[T] | tuple[T, ...], current: T | None = None) -> T:
    """A random one of *options*, not *current* when there's anything else
    (the "Surprise me" buttons)."""
    import random

    others = [o for o in options if o != current] or list(options)
    return random.choice(others)
