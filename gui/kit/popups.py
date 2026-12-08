"""gui/kit/popups.py - small windows over the page: a countdown before something
happens, a progress bar while something gets ready.

The window shows them (gui/qml/popups/<Kind>.qml, made with the Python object
as its ``model``); without a window (tests, the command line) they still run,
unseen, and tests can press their buttons."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ui
from core.i18n import t


class Popups(QObject):
    """Where pop-ups are sent (the shell's QML listens)."""

    requested = Signal(str, QObject)  # the QML kind, its model

    def __init__(self) -> None:
        super().__init__()
        self.shown: list[QObject] = []  # open now, newest last (for tests)

    def show(self, kind: str, model: QObject) -> None:
        self.shown.append(model)
        self.requested.emit(kind, model)

    def closed(self, model: QObject) -> None:
        if model in self.shown:
            self.shown.remove(model)


popups = Popups()


class Countdown(QObject):
    """Counts *seconds* down, then calls *on_done*; Cancel (or Escape) calls
    *on_cancel* instead, as does *keep_going* turning False (asked every second)."""

    changed = Signal()
    closing = Signal()

    def __init__(
        self,
        *,
        title: str,
        message: Callable[[int], str],
        now_label: str,
        seconds: int,
        on_done: Callable[[], object],
        on_cancel: Callable[[], object],
        keep_going: Callable[[], bool] = lambda: True,
    ) -> None:
        super().__init__()
        self._title, self._message, self._now = title, message, now_label
        self._left = max(0, seconds)
        self._on_done, self._on_cancel, self._keep_going = on_done, on_cancel, keep_going
        self._job = ""
        self._open = True
        popups.show("Countdown", self)
        self._tick()

    @property
    def seconds_left(self) -> int:
        return self._left

    def _g_title(self) -> str:
        return self._title

    def _g_text(self) -> str:
        return self._message(self._left)

    def _g_now(self) -> str:
        return self._now

    title = Property(str, _g_title, constant=True)  # type: ignore[assignment]
    text = Property(str, _g_text, notify=changed)  # type: ignore[assignment]
    nowLabel = Property(str, _g_now, constant=True)  # type: ignore[assignment]

    def _tick(self) -> None:
        if not self._open:
            return
        if not self._keep_going():
            self.cancel()
            return
        if self._left <= 0:
            self.finish()
            return
        self.changed.emit()
        self._left -= 1
        self._job = ui.after(1000, self._tick)

    def _close(self) -> bool:
        if not self._open:
            return False
        self._open = False
        ui.after_cancel(self._job)
        popups.closed(self)
        self.closing.emit()
        return True

    @Slot()
    def finish(self) -> None:
        """ "Do it now" (or the time ran out)."""
        if self._close():
            self._on_done()

    @Slot()
    def cancel(self) -> None:
        if self._close():
            self._on_cancel()


class Busy(QObject):
    """A progress bar while something gets ready: ``busy = Busy(title, text)``,
    ``busy.set(0.4)`` (any thread), ``busy.close()``.  With *on_cancel*, a Cancel
    button calls it (``cancelled`` is True from then on, for a worker to read)."""

    changed = Signal()
    closing = Signal()

    def __init__(
        self, title: str, text: str, on_cancel: Callable[[], object] | None = None
    ) -> None:
        super().__init__()
        self._title, self._text, self._fraction = title, text, -1.0
        self._on_cancel = on_cancel
        self.cancelled = False
        popups.show("Busy", self)

    def _g_title(self) -> str:
        return self._title

    def _g_text(self) -> str:
        return self._text

    def _g_fraction(self) -> float:
        return self._fraction

    def _g_cancellable(self) -> bool:
        return self._on_cancel is not None

    title = Property(str, _g_title, constant=True)  # type: ignore[assignment]
    text = Property(str, _g_text, constant=True)  # type: ignore[assignment]
    fraction = Property(float, _g_fraction, notify=changed)  # type: ignore[assignment]
    cancellable = Property(bool, _g_cancellable, constant=True)  # type: ignore[assignment]

    @Slot()
    def cancel(self) -> None:
        if self._on_cancel is not None and not self.cancelled:
            self.cancelled = True
            self._on_cancel()

    def set(self, fraction: float) -> None:
        if not ui.on_main_thread():
            ui.call_soon(self.set, fraction)
            return
        self._fraction = max(0.0, min(1.0, fraction))
        self.changed.emit()

    def close(self) -> None:
        if not ui.on_main_thread():
            ui.call_soon(self.close)
            return
        popups.closed(self)
        self.closing.emit()


__all__ = ["Busy", "Countdown", "popups", "t"]
