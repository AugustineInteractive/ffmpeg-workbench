"""gui/kit/file_list.py - a list of files a page works through (Tk's Listbox with
Add files / Add a folder / Remove / Clear under it).

    self.files = FileList(kind="video", title=t("proxy.add_camera_files"),
                          folder_filter=lambda path: path.lower().endswith(VIDEO_EXTS))
    self.files.paths                      # in order
    self.files.add(path)                  # False when it's not a file or already there

QML: ``FileList { list: page.parts.files }`` (gui/pages/transcoder/FileList.qml):
rows that can be selected (Ctrl / Shift for more), files and folders dropped on
it, and the four buttons.  A page that adds a folder its own way gives
*on_add_folder(folder)*; *on_change()* runs after every change.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import filekinds
from gui.kit import dialogs
from gui.kit.page import _local_path


def media_file(path: str) -> bool:
    """A video or sound file (by its name), not a hidden one."""
    name = os.path.basename(path)
    return not name.startswith(".") and filekinds.kind_of(path) in ("video", "audio")


class FileList(QObject):
    page_part = True
    changed = Signal()

    def __init__(
        self,
        *,
        kind: str = "media",
        title: str = "",
        folder_filter: Callable[[str], bool] = media_file,
        on_add_folder: Callable[[str], object] | None = None,
        on_change: Callable[[], object] | None = None,
    ) -> None:
        super().__init__()
        self._kind = kind
        self._title = title
        self._filter = folder_filter
        self._on_add_folder = on_add_folder
        self._on_change = on_change
        self.paths: list[str] = []
        self._shown: dict[str, str] = {}
        self._selected: set[int] = set()
        self._anchor = -1

    # ── Python ─────────────────────────────────────────────────────────────
    def add(self, path: str, shown: str = "") -> bool:
        """*path* at the end (shown as *shown*, else its name); False when it isn't
        a file or is already in the list."""
        if not os.path.isfile(path) or path in self.paths:
            return False
        self.paths.append(path)
        if shown:
            self._shown[path] = shown
        self._changed()
        return True

    def add_folder(self, folder: str) -> None:
        """The files in *folder* (not its sub-folders) that the list takes, by name."""
        if self._on_add_folder is not None:
            self._on_add_folder(folder)
            return
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if os.path.isfile(path) and self._filter(path):
                self.add(path)

    def selected(self) -> list[int]:
        return sorted(i for i in self._selected if i < len(self.paths))

    def remove(self, indexes: Sequence[int]) -> None:
        for i in sorted(set(indexes), reverse=True):
            if 0 <= i < len(self.paths):
                self._shown.pop(self.paths.pop(i), None)
        self._selected.clear()
        self._changed()

    def _changed(self) -> None:
        self.changed.emit()
        if self._on_change is not None:
            self._on_change()

    # ── QML ────────────────────────────────────────────────────────────────
    def _g_rows(self) -> list[dict[str, Any]]:
        return [
            {
                "name": self._shown.get(p) or os.path.basename(p),
                "path": p,
                "selected": i in self._selected,
            }
            for i, p in enumerate(self.paths)
        ]

    def _g_count(self) -> int:
        return len(self.paths)

    def _g_any_selected(self) -> bool:
        return bool(self.selected())

    rows = Property("QVariantList", _g_rows, notify=changed)  # type: ignore[assignment]
    count = Property(int, _g_count, notify=changed)  # type: ignore[assignment]
    anySelected = Property(bool, _g_any_selected, notify=changed)  # type: ignore[assignment]

    @Slot()
    def addFiles(self) -> None:
        for path in dialogs.ask_open_many(self._kind, title=self._title):
            self.add(path)

    @Slot()
    def addFolder(self) -> None:
        folder = dialogs.ask_directory()
        if folder:
            self.add_folder(folder)

    @Slot(int, bool, bool)
    def select(self, index: int, more: bool = False, span: bool = False) -> None:
        """A row clicked: alone, added to the selection (Ctrl) or up to it (Shift)."""
        if span and self._anchor >= 0:
            lo, hi = sorted((self._anchor, index))
            self._selected |= set(range(lo, hi + 1))
        elif more:
            self._selected ^= {index}
            self._anchor = index
        else:
            self._selected = {index}
            self._anchor = index
        self.changed.emit()

    @Slot()
    def removeSelected(self) -> None:
        self.remove(self.selected())

    @Slot()
    def clear(self) -> None:
        self.paths.clear()
        self._shown.clear()
        self._selected.clear()
        self._changed()

    @Slot("QVariantList", result=bool)
    def drop(self, urls: Sequence[Any]) -> bool:
        """Files (or folders) dropped on the list."""
        took = False
        for url in urls:
            path = _local_path(url)
            if path and os.path.isdir(path):
                self.add_folder(path)
                took = True
            elif path:
                took = self.add(path) or took
        return took
