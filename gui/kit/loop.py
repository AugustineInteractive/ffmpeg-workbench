"""gui/kit/loop.py - core.ui's event loop, on Qt.

core.ui hands work from worker threads to the window's thread through an
``EventLoop``: something with Tk's ``after(ms, fn)`` and ``after_cancel(id)``.
:class:`QtLoop` is that, made of single-shot QTimers, so core.ui (and
core.ui.debounce) work unchanged under Qt.

    loop = QtLoop()
    ui.install(loop)           # once, on the GUI thread, after QApplication exists
"""

from __future__ import annotations

import itertools
import logging
from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer

logger = logging.getLogger("crossfader.gui")


class QtLoop(QObject):
    """``after`` / ``after_cancel`` on the Qt event loop (GUI thread only)."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._timers: dict[str, QTimer] = {}
        self._ids = itertools.count(1)

    def after(self, ms: int, func: Callable[[], object], /) -> str:
        key = f"after#{next(self._ids)}"
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(max(0, int(ms)))

        def fire() -> None:
            self._timers.pop(key, None)
            timer.deleteLater()
            func()

        timer.timeout.connect(fire)
        self._timers[key] = timer
        timer.start()
        return key

    def after_cancel(self, id: str, /) -> None:
        timer = self._timers.pop(id, None)
        if timer is not None:
            timer.stop()
            timer.deleteLater()

    def pending(self) -> int:
        """How many calls are waiting (for tests)."""
        return len(self._timers)
