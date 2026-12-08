"""
core/ui.py - Hand work to the UI thread safely.

The window may only be touched from its own thread.  Workers put callables on
a queue which the UI thread drains every few milliseconds.

    from core import ui
    ui.install(loop)                      # once, when the window is made (gui/app.py)
    ui.call_soon(page.show_text, "Done")  # from any thread

Background work itself goes through core.tasks.submit, which delivers its
result here.
"""

from __future__ import annotations

import contextlib
import gc
import logging
import queue
import threading
from collections.abc import Callable, Generator
from dataclasses import dataclass
from typing import Any, Protocol


class EventLoop(Protocol):
    """What the engine needs from a window: ``after`` and ``after_cancel``
    (gui/kit/loop.py's QtLoop)."""

    def after(self, ms: int, func: Callable[[], object], /) -> str: ...
    def after_cancel(self, id: str, /) -> None: ...


_Call = tuple[Callable[..., object], tuple[Any, ...], dict[str, Any]]

logger = logging.getLogger("crossfader.ui")

_q: queue.SimpleQueue[_Call] = queue.SimpleQueue()


@dataclass
class _State:
    """This module's state: set as the program runs (one object, no globals)."""

    root: EventLoop | None = None
    main_ident: int | None = None
    poll_ms: int = 15
    quiet_ms: int = 0
    collecting: bool = False  # the cycle collector runs on the UI thread (_collect)


_state = _State()
_IDLE_MS = 100
_BATCH = 400
_COLLECT_MS = 2000  # the young objects' cycles, this often
_FULL_EVERY = 15  # and everything, every this many times (30 s)


def install(root: EventLoop, poll_ms: int = 15) -> None:
    """Start draining the queue on *root*'s event loop (call on the UI thread)."""
    _state.root = root
    _state.main_ident = threading.get_ident()
    _state.poll_ms = max(5, int(poll_ms))
    root.after(_state.poll_ms, _drain)
    if not _state.collecting:
        _state.collecting = True
        gc.disable()  # see _collect
        root.after(_COLLECT_MS, _collect)


def _collect(n: int = 0) -> None:
    """Python's cycle collector, on the UI thread only.  Left to itself it runs on
    whichever thread happens to allocate - a worker, often - and a Qt object
    freed there (a closed page's variable, a picture) can crash the program.
    So it is switched off and run here, a little every couple of seconds and in
    full now and then."""
    root = _state.root
    if root is None:
        _state.collecting = False
        gc.enable()
        return
    gc.collect(1 if n % _FULL_EVERY else 2)
    with contextlib.suppress(Exception):  # the window is closing
        root.after(_COLLECT_MS, lambda: _collect(n + 1))


def installed() -> bool:
    return _state.root is not None


@contextlib.contextmanager
def hosted_by(root: EventLoop, poll_ms: int = 15) -> Generator[None]:
    """Hand UI calls to *root* for a while (a throwaway window in a test); the
    window that had them before gets them back afterwards."""
    previous: tuple[EventLoop | None, int | None, int] = (
        _state.root,
        _state.main_ident,
        _state.poll_ms,
    )
    install(root, poll_ms)
    try:
        yield
    finally:
        _state.root, _state.main_ident, _state.poll_ms = previous
        if _state.root is not None:
            _state.root.after(_state.poll_ms, _drain)  # its drain loop moved to *root*: restart it


def on_main_thread() -> bool:
    if _state.main_ident is None:
        return threading.current_thread() is threading.main_thread()
    return threading.get_ident() == _state.main_ident


def _drain() -> None:
    did_work = False
    try:
        for _ in range(_BATCH):
            try:
                fn, args, kwargs = _q.get_nowait()
            except queue.Empty:
                break
            did_work = True
            try:
                fn(*args, **kwargs)
            except Exception:  # never let one bad callback stop the pump
                logger.exception("UI callback %r failed", getattr(fn, "__name__", fn))
    finally:
        root = _state.root
        if root is not None:
            # Every _state.poll_ms while there is work; when idle, back off gradually to
            # _IDLE_MS so an idle app doesn't wake the CPU 66 times a second.
            _state.quiet_ms = 0 if did_work else min(_IDLE_MS, _state.quiet_ms + _state.poll_ms)
            try:
                root.after(max(_state.poll_ms, _state.quiet_ms), _drain)
            except RuntimeError:
                logger.debug("_drain: the window is gone", exc_info=True)


def call_soon(fn: Callable[..., object], *args: Any, **kwargs: Any) -> None:
    """Run ``fn(*args, **kwargs)`` on the UI thread as soon as possible.
    Safe to call from any thread."""
    if _state.root is None:
        # Not installed (e.g. a page built in isolation): best effort.
        if on_main_thread():
            fn(*args, **kwargs)
            return
        logger.warning("ui.call_soon before install(); dropping %r", fn)
        return
    _q.put((fn, args, kwargs))


def after(ms: int, fn: Callable[[], object]) -> str:
    """Run *fn* on the window's thread in *ms* milliseconds (from any thread); the
    id it returns cancels it with :func:`after_cancel` ("" when handed over from
    a worker, or with no window: then it runs as soon as possible)."""
    root = _state.root
    if root is None or not on_main_thread():
        call_soon(fn)
        return ""
    return root.after(max(0, int(ms)), fn)


def after_cancel(job: str) -> None:
    root = _state.root
    if root is not None and job:
        with contextlib.suppress(Exception):
            root.after_cancel(job)


def debounce(widget: EventLoop, delay_ms: int, fn: Callable[[], None]) -> Callable[..., None]:
    """Return a callable that runs *fn* once, *delay_ms* after the last call
    (main thread only) - e.g. for regenerating a preview while dragging."""
    state: dict[str, str | None] = {"after": None}

    def trigger(*_a: object) -> None:
        pending = state["after"]
        if pending is not None:
            try:
                widget.after_cancel(pending)
            except RuntimeError:
                logger.debug("trigger: best-effort step failed", exc_info=True)
        state["after"] = widget.after(delay_ms, _fire)

    def _fire() -> None:
        state["after"] = None
        fn()

    return trigger
