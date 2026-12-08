"""gui/kit/note.py - a line a page shows that is not a setting: a report
("12 parts kept, 0:42 removed"), a status, whether a side job is running.

    self.report = Note()                  # QML: Hint { text: page.parts.report.text }
    self.report.set("...")                # any thread
    self.report.set_busy(True)            # QML: page.parts.report.busy

Unlike a Var it is never saved in presets, job files or Builder recipes."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal

from core import ui


class Note(QObject):
    page_part = True
    changed = Signal()

    def __init__(self, text: str = "") -> None:
        super().__init__()
        self._text = text
        self._busy = False
        self._tone = ""

    def set(self, text: str, tone: str = "") -> None:
        """Show *text*; *tone* "ok", "bad" or "" colours it."""
        if not ui.on_main_thread():
            ui.call_soon(self.set, text, tone)
            return
        self._text, self._tone = text, tone
        self.changed.emit()

    def set_busy(self, busy: bool) -> None:
        if not ui.on_main_thread():
            ui.call_soon(self.set_busy, busy)
            return
        self._busy = bool(busy)
        self.changed.emit()

    def get(self) -> str:
        return self._text

    @property
    def is_busy(self) -> bool:
        return self._busy

    def _g_text(self) -> str:
        return self._text

    def _g_busy(self) -> bool:
        return self._busy

    def _g_tone(self) -> str:
        return self._tone

    text = Property(str, _g_text, notify=changed)  # type: ignore[assignment]
    busy = Property(bool, _g_busy, notify=changed)  # type: ignore[assignment]
    tone = Property(str, _g_tone, notify=changed)  # type: ignore[assignment]
