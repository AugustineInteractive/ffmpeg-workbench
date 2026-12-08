"""gui/kit/crash.py - the window that tells a person something went wrong.

core/logs.py logs every uncaught exception and hands it to a presenter; the
window installs :func:`show_crash` (a pop-up with the details, Copy and Open log
folder), so the engine never needs to know about windows."""

from __future__ import annotations

import os
import time

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtGui import QGuiApplication

from core.hardware import open_in_explorer
from core.logs import log_file
from gui.kit.popups import popups

_last = [0.0]


class Crash(QObject):
    closing = Signal()

    def __init__(self, title: str, summary: str, details: str) -> None:
        super().__init__()
        self._title, self._summary, self._details = title, summary, details

    def _g_title(self) -> str:
        return self._title

    def _g_summary(self) -> str:
        return self._summary

    def _g_details(self) -> str:
        return self._details

    title = Property(str, _g_title, constant=True)  # type: ignore[assignment]
    summary = Property(str, _g_summary, constant=True)  # type: ignore[assignment]
    details = Property(str, _g_details, constant=True)  # type: ignore[assignment]

    @Slot()
    def copy(self) -> None:
        QGuiApplication.clipboard().setText(self._details)

    @Slot()
    def openLogFolder(self) -> None:
        open_in_explorer(os.path.dirname(log_file()))

    @Slot()
    def close(self) -> None:
        popups.closed(self)
        self.closing.emit()


def show_crash(title: str, summary: str, details: str) -> None:
    """The error, with its details (at most one window every 3 s: a storm of errors
    gets one)."""
    now = time.monotonic()
    if now - _last[0] < 3.0:
        return
    _last[0] = now
    popups.show("Crash", Crash(title, summary, details))
