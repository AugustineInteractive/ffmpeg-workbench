"""Timeline Editor: the media bin - the files brought in, to put on a track."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import filekinds
from gui.kit import dialogs
from gui.kit.page import _local_path


class MediaBin(QObject):
    """*files* is the page's list of media (kept in order); *place(path, kind)*
    puts one on the first track of *kind* ("main", "overlay", "audio")."""

    page_part = True
    changed = Signal()

    def __init__(self, files: list[str], place: Callable[[str, str], object]) -> None:
        super().__init__()
        self.files = files
        self._place = place
        self.chosen = -1

    def add(self, path: str) -> None:
        """*path* into the bin (once), chosen."""
        if path not in self.files:
            self.files.append(path)
        self.chosen = self.files.index(path)
        self.changed.emit()

    def chosen_path(self) -> str:
        return self.files[self.chosen] if 0 <= self.chosen < len(self.files) else ""

    def place_chosen(self, kind: str) -> None:
        path = self.chosen_path()
        if path:
            self._place(path, kind)

    # ── QML ──────────────────────────────────────────────────────────────────
    def _g_items(self) -> list[dict[str, str]]:
        return [
            {"name": os.path.basename(p), "path": p, "kind": filekinds.kind_of(p)}
            for p in self.files
        ]

    def _g_chosen(self) -> int:
        return self.chosen

    items = Property("QVariantList", _g_items, notify=changed)  # type: ignore[assignment]
    current = Property(int, _g_chosen, notify=changed)  # type: ignore[assignment]

    @Slot(int)
    def choose(self, index: int) -> None:
        if 0 <= index < len(self.files):
            self.chosen = index
            self.changed.emit()

    @Slot(str)
    def put(self, kind: str) -> None:
        """The chosen file onto the first track of *kind*."""
        self.place_chosen(kind)

    @Slot()
    def browse(self) -> None:
        for path in dialogs.ask_open_many("media_photos"):
            self.add(path)

    @Slot("QVariantList", result=bool)
    def drop(self, urls: Sequence[Any]) -> bool:
        took = False
        for url in urls:
            path = _local_path(url)
            if path and os.path.isfile(path):
                self.add(path)
                took = True
        return took
