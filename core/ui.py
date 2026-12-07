"""
core/ui.py - Hand work to the Tk main thread safely.

Tk is single-threaded.  Calling ``widget.after()`` (or any widget method)
from a worker thread works only by accident: it raises "main thread is not in
main loop" before the loop starts and can dead-lock when the main thread is
waiting on that worker.  Instead, workers put callables on a queue which the
main thread drains every few milliseconds.

    from core import ui
    ui.install(root)                      # once, in App.__init__
    ui.call_soon(label.config, text="Done")   # from any thread

Background work itself goes through core.tasks.submit, which delivers its
result here.
"""

from __future__ import annotations

import contextlib
import gc
import logging
import queue
import sys
import threading
from collections.abc import Callable, Generator
from dataclasses import dataclass
from typing import Any, Protocol


class EventLoop(Protocol):
    """What the engine needs from a window: Tk's ``after`` and ``after_cancel``."""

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
    collecting: bool = False  # the cycle collector runs on the Tk thread (_collect)
    guarded: bool = False  # Tk variables and pictures are freed on the Tk thread (_guard)
    off_thread: int = 0  # how many a worker thread let go of (handed to the Tk thread)


_state = _State()
_IDLE_MS = 100
_BATCH = 400
_COLLECT_MS = 2000  # the young objects' cycles, this often
_FULL_EVERY = 15  # and everything, every this many times (30 s)


def install(root: EventLoop, poll_ms: int = 15) -> None:
    """Start draining the queue on *root*'s event loop (call on the Tk thread)."""
    _state.root = root
    _state.main_ident = threading.get_ident()
    _state.poll_ms = max(5, int(poll_ms))
    root.after(_state.poll_ms, _drain)
    _guard()
    if not _state.collecting:
        _state.collecting = True
        gc.disable()  # see _collect
        root.after(_COLLECT_MS, _collect)


def _collect(n: int = 0) -> None:
    """Python's cycle collector, on the Tk thread only.  Left to itself it runs on
    whichever thread happens to allocate - a worker, often - and a Tk object
    freed there (a closed page's variable, a picture) aborts the whole program.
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


def _guard() -> None:
    """Make Tk variables and pictures safe to let go of on any thread.

    When the last reference to a ``tk.StringVar`` or a ``PhotoImage`` goes
    away, Python frees it at once on whichever thread let go - a worker that
    finished with a page's value, say - and freeing it calls into Tcl, which
    only the Tk thread may do (a crash, not an error).  So their finalisers
    are wrapped: on the Tk thread they run as before; on any other thread the
    Tcl clean-up is handed to the Tk thread instead (counted in
    :func:`released_off_thread`, for the tests)."""
    if _state.guarded:
        return
    _state.guarded = True
    import tkinter

    var_del = tkinter.Variable.__del__
    image_del = tkinter.Image.__del__

    def variable_del(self: tkinter.Variable) -> None:
        if _state.root is None or on_main_thread():
            var_del(self)
            return
        app, name, cmds = self._tk, self._name, self._tclCommands  # pyright: ignore[reportAttributeAccessIssue,reportUnknownMemberType,reportUnknownVariableType]
        self._tk = None  # pyright: ignore[reportAttributeAccessIssue] - the original does nothing now
        _state.off_thread += 1
        if app is not None:
            call_soon(_unset_variable, app, name, cmds)

    def picture_del(self: tkinter.Image) -> None:
        if _state.root is None or on_main_thread():
            image_del(self)
            return
        app, name = getattr(self, "tk", None), self.name
        self.name = None  # pyright: ignore[reportAttributeAccessIssue] - the original does nothing now
        _state.off_thread += 1
        if app is not None and name:
            call_soon(_delete_picture, app, name)

    tkinter.Variable.__del__ = variable_del  # pyright: ignore[reportAttributeAccessIssue]
    tkinter.Image.__del__ = picture_del  # pyright: ignore[reportAttributeAccessIssue]


def _unset_variable(app: Any, name: str, cmds: Any) -> None:
    with contextlib.suppress(Exception):  # the window is gone
        if app.getboolean(app.call("info", "exists", name)):
            app.globalunsetvar(name)
        for cmd in cmds or ():
            app.deletecommand(cmd)


def _delete_picture(app: Any, name: str) -> None:
    with contextlib.suppress(Exception):  # the window is gone
        app.call("image", "delete", name)


def released_off_thread() -> int:
    """How many Tk variables and pictures a worker thread let go of (made safe)."""
    return _state.off_thread


def tk_error() -> type[Exception]:
    """tkinter.TclError, without importing Tk here."""
    tkinter = sys.modules.get("tkinter")
    return tkinter.TclError if tkinter is not None else RuntimeError


def tk_default_root() -> Any:
    """Tk's default root window, if Tk is loaded and has one (without loading Tk)."""
    tkinter = sys.modules.get("tkinter")
    return getattr(
        tkinter, "_default_root", None
    )  # Tk keeps it private; this is the one place we read it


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
            except Exception as exc:  # never let one bad callback stop the pump
                name = getattr(fn, "__name__", fn)
                if isinstance(exc, tk_error()) and "invalid command name" in str(exc):
                    # background work finishing after its page was closed: nothing to update
                    logger.debug("UI callback %r: its widget is gone", name)
                else:
                    logger.exception("UI callback %r failed", name)
    finally:
        root = _state.root
        if root is not None:
            # Every _state.poll_ms while there is work; when idle, back off gradually to
            # _IDLE_MS so an idle app doesn't wake the CPU 66 times a second.
            _state.quiet_ms = 0 if did_work else min(_IDLE_MS, _state.quiet_ms + _state.poll_ms)
            try:
                root.after(max(_state.poll_ms, _state.quiet_ms), _drain)
            except tk_error():
                logger.debug("_drain: the window is gone", exc_info=True)


def call_soon(fn: Callable[..., object], *args: Any, **kwargs: Any) -> None:
    """Run ``fn(*args, **kwargs)`` on the Tk thread as soon as possible.
    Safe to call from any thread."""
    if _state.root is None:
        # Not installed (e.g. a tab built in isolation): best effort.
        if on_main_thread():
            fn(*args, **kwargs)
            return
        r = tk_default_root()
        if r is not None:
            r.after(0, lambda: fn(*args, **kwargs))
            return
        logger.warning("ui.call_soon before install(); dropping %r", fn)
        return
    _q.put((fn, args, kwargs))


def debounce(widget: EventLoop, delay_ms: int, fn: Callable[[], None]) -> Callable[..., None]:
    """Return a callable that runs *fn* once, *delay_ms* after the last call
    (main thread only) - e.g. for regenerating a preview while dragging."""
    state: dict[str, str | None] = {"after": None}

    def trigger(*_a: object) -> None:
        pending = state["after"]
        if pending is not None:
            try:
                widget.after_cancel(pending)
            except tk_error():
                logger.debug("trigger: best-effort step failed", exc_info=True)
        state["after"] = widget.after(delay_ms, _fire)

    def _fire() -> None:
        state["after"] = None
        fn()

    return trigger
