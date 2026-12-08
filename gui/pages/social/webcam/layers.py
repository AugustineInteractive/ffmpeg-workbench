"""Webcam Studio: the layer stack beside the preview - one row a layer, in the
order they are seen (the top row is in front), each saying what it shows,
with an eye to hide or show it and arrows to move it to the front or the
back.  Clicking a row chooses the layer every settings tab below edits."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, NamedTuple

from PySide6.QtCore import Property, QObject, Signal, Slot

from core.i18n import t
from core.webcam import stack as st
from gui.bridge import tidy


class LayerActions(NamedTuple):
    """What the rows' buttons do (each given the layer's key)."""

    select: Callable[[int], object]
    move: Callable[[int, int], object]  # key, +1 towards the front / -1 the back
    toggle: Callable[[int], object]
    remove: Callable[[int], object]
    add: Callable[[], object]


def what(source: st.SourceChoice, cameras: Sequence[Any] = ()) -> str:
    """A layer's row text: what it shows, plainly ("📷 Camera: HD Webcam")."""
    kind, detail = st.describe(source)
    if kind == "camera":
        found = st.camera_named(cameras, detail) if cameras else None
        name = found.label if found is not None else detail
        return t("webcam.row_camera", name=st.short(name)) if name else t("webcam.what_camera")
    if kind == "videos":
        return t("webcam.row_videos", n=detail)
    if kind == "off":
        return t("webcam.row_off")
    name = st.short(detail) if detail else t("webcam.no_file")
    return t(f"webcam.row_{kind}", name=name)


def kind_name(source: st.SourceChoice) -> str:
    """Just what kind of layer it is ("📷 Camera", "🎞 Video", "Nothing (empty)")."""
    kind, _detail = st.describe(source)
    return t(f"webcam.what_{kind}")


def where(stack: st.Stack, key: int) -> str:
    """Where a layer is, in words ("in front", "at the back, hidden")."""
    place = t(f"webcam.where_{stack.where(key)}")
    if not stack.get(key).look.get("visible", True):
        return t("webcam.where_hidden", where=place)
    return place


def editing(stack: st.Stack, whole_video: bool = False) -> str:
    """The line over the settings tabs: which layer they edit ("Editing: 📷
    Camera (in front)"), or - on a tab for the whole video - that it is."""
    if whole_video:
        return t("webcam.editing_all")
    layer = stack.selected
    return t("webcam.editing", what=kind_name(layer.source), where=where(stack, layer.key))


ICONS = {
    "camera": "camera",
    "video": "film",
    "videos": "film",
    "picture": "image",
    "off": "square-dashed",
}


class LayerList(QObject):
    """The stack of layers as the QML draws it (``rows``, front first)."""

    page_part = True
    changed = Signal()

    def __init__(self, stack: st.Stack, actions: LayerActions) -> None:
        super().__init__()
        self._stack = stack
        self._actions = actions
        self.cameras: list[Any] = []

    def row(self, key: int) -> dict[str, object]:
        """One layer's row: its text (as 1.4 wrote it), the icon, and its state."""
        stack = self._stack
        layer = stack.get(key)
        visible = bool(layer.look.get("visible", True))
        text = what(layer.source, self.cameras)
        shown = text if visible else t("webcam.row_hidden", what=text)
        return {
            "key": key,
            "text": shown,
            "label": tidy(shown),
            "icon": ICONS[st.describe(layer.source)[0]],
            "visible": visible,
            "chosen": stack.chosen == key,
            "up": stack.can_move(key, 1),
            "down": stack.can_move(key, -1),
            "removable": len(stack.layers) > 2,
        }

    def _g_rows(self) -> list[dict[str, object]]:
        return [self.row(layer.key) for layer in self._stack.front_first()]

    def _g_full(self) -> bool:
        return len(self._stack.layers) >= st.MOST_LAYERS

    rows = Property("QVariantList", _g_rows, notify=changed)  # type: ignore[assignment]
    full = Property(bool, _g_full, notify=changed)  # type: ignore[assignment]

    def refresh(self) -> None:
        self.changed.emit()

    @Slot(int)
    def select(self, key: int) -> None:
        self._actions.select(key)

    @Slot(int, int)
    def move(self, key: int, step: int) -> None:
        self._actions.move(key, step)

    @Slot(int)
    def toggle(self, key: int) -> None:
        self._actions.toggle(key)

    @Slot(int)
    def remove(self, key: int) -> None:
        self._actions.remove(key)

    @Slot()
    def add(self) -> None:
        self._actions.add()
