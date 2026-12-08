"""gui/pages/social/youtube/history.py - the download history (kept between
sessions) and its list; a double click shows a download in its folder."""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core.hardware import open_in_explorer, reveal_file
from core.i18n import t
from gui.kit import dialogs
from gui.pages.social.youtube.shared import history_file


def load_history() -> list[dict[str, Any]]:
    try:
        if os.path.isfile(history_file()):
            with open(history_file(), encoding="utf-8") as f:
                return list(json.load(f))
    except (OSError, ValueError):
        pass
    return []


class History(QObject):
    """The "Download history" (show/hide, clear) and the list under it."""

    page_part = True
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.entries = load_history()
        self.visible = True

    def _g_rows(self) -> list[dict[str, str]]:
        return [
            {
                "date": str(e.get("ts", "")),
                "title": str(e.get("title", ""))[:50],
                "duration": str(e.get("duration", "")),
                "file": str(e.get("file", "")),
            }
            for e in reversed(self.entries[-200:])
        ]

    def _g_visible(self) -> bool:
        return self.visible

    rows = Property("QVariantList", _g_rows, notify=changed)  # type: ignore[assignment]
    shown = Property(bool, _g_visible, notify=changed)  # type: ignore[assignment]

    def add(self, title: str, duration: str, url: str, file_path: str) -> None:
        """A finished download, saved at once (call on the window's thread)."""
        self.entries.append(
            {
                "ts": datetime.now().isoformat(timespec="seconds"),
                "title": title,
                "duration": duration,
                "url": url,
                "file": file_path,
            }
        )
        self._save()
        self.changed.emit()

    def _save(self) -> None:
        try:
            with open(history_file(), "w", encoding="utf-8") as f:
                json.dump(self.entries, f, indent=2, ensure_ascii=False)
        except (OSError, ValueError):
            pass

    @Slot()
    def toggle(self) -> None:
        self.visible = not self.visible
        self.changed.emit()

    @Slot(str)
    def open_file(self, fpath: str) -> None:
        if os.path.isfile(fpath):
            reveal_file(fpath)
        elif os.path.isdir(fpath):
            open_in_explorer(fpath)

    @Slot()
    def clear(self) -> None:
        if dialogs.askyesno(t("msg.clear_history_title"), t("msg.delete_all_history")):
            self.entries = []
            self._save()
            self.changed.emit()
