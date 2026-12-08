"""gui/kit/step_view.py - a tool's page drawn as a step (gui/kit/step_mode.py):
what the step takes care of is hidden - the box holding the file it reads, where
it saves, the encoder (unless the tool's encoding is the point: a GIF, a size
target) and the Render button; a card left with nothing in it goes too.  A page
marks anything else a step has no use for (its own Run button, say) with
``objectName: "stepHidden"``."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from PySide6.QtCore import QObject
from PySide6.QtQuick import QQuickItem

#: Wb components a person changes something with (a card holding one stays)
_CONTROLS = (
    "Check",
    "Choice",
    "Field",
    "Slider",
    "Radio",
    "Button",
    "Preview",
    "CompareView",
    "SoundOptions",
    "SpanFields",
    "MomentField",
    "ColourButton",
    "FileRow",
    "FramePicker",
    "RangeBar",
    "LogView",
    "QQuickTextField",
    "QQuickTextArea",
    "QQuickCheckBox",
    "QQuickComboBox",
    "QQuickSlider",
    "QQuickSpinBox",
    "QQuickButton",
)


def kind(item: QObject) -> str:
    """What a QML item is: its component's name ("FileRow", "Section"...)."""
    name = item.metaObject().className()
    return name.split("_QMLTYPE_")[0].split("_QML_")[0]


def _children(item: QQuickItem) -> list[QQuickItem]:
    return list(item.childItems())


def walk(item: QQuickItem, skip: set[int] | None = None) -> Iterator[QQuickItem]:
    """*item* and everything under it, depth first (not under the items in *skip*)."""
    stack = [item]
    while stack:
        it = stack.pop()
        if skip and id(it) in skip:
            continue
        yield it
        stack.extend(reversed(_children(it)))


def _box_path(item: QObject) -> str:
    box: Any = item.property("box")
    path = getattr(box, "path", "") if box is not None else ""
    return str(path or "")


def adapt(view: QObject, input_path: str, *, own_format: bool) -> list[QQuickItem]:
    """Hide the parts of the page drawn as *view* that a step takes care of; the
    items hidden."""
    if not isinstance(view, QQuickItem):
        return []
    hidden: list[QQuickItem] = []
    keys: set[int] = set()

    def hide(it: QQuickItem) -> None:
        it.setVisible(False)
        hidden.append(it)
        keys.add(id(it))

    for it in list(walk(view)):
        if _step_takes_care_of(it, input_path, own_format):
            hide(it)
    for it in list(walk(view, keys)):
        if kind(it) in ("Section", "OutputSection") and not _holds_controls(it, keys):
            hide(it)
    return hidden


def _step_takes_care_of(it: QQuickItem, input_path: str, own_format: bool) -> bool:
    k = kind(it)
    if k in ("OutputRow", "RenderButton") or it.objectName() == "stepHidden":
        return True
    if k in ("EncoderBox", "OutputSection"):
        return not own_format
    return k == "FileRow" and bool(input_path) and _box_path(it) == input_path


def _holds_controls(section: QQuickItem, hidden: set[int]) -> bool:
    return any(kind(it).startswith(_CONTROLS) for it in walk(section, hidden) if it is not section)


__all__ = ["adapt", "kind", "walk"]
