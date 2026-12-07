"""
tabs/kit/tk_release.py - Tk variables and pictures are always freed on the Tk thread.

Installed once with the window (shell/app.py), next to core.ui's queue.
"""

from __future__ import annotations

import contextlib
import tkinter
from dataclasses import dataclass
from typing import Any

from core import ui


@dataclass
class _State:
    installed: bool = False
    off_thread: int = 0  # how many a worker thread let go of (handed to the Tk thread)


_state = _State()


def install(root: ui.EventLoop) -> None:
    """Start core.ui's queue on *root* (:func:`core.ui.install`), and make Tk variables and pictures safe to let go of on any thread.

    When the last reference to a ``tk.StringVar`` or a ``PhotoImage`` goes
    away, Python frees it at once on whichever thread let go - a worker that
    finished with a page's value, say - and freeing it calls into Tcl, which
    only the Tk thread may do (a crash, not an error).  So their finalisers
    are wrapped: on the Tk thread they run as before; on any other thread the
    Tcl clean-up is handed to the Tk thread instead (counted in
    :func:`released_off_thread`, for the tests)."""
    ui.install(root)
    if _state.installed:
        return
    _state.installed = True

    var_del = tkinter.Variable.__del__
    image_del = tkinter.Image.__del__

    def variable_del(self: tkinter.Variable) -> None:
        if not ui.installed() or ui.on_main_thread():
            var_del(self)
            return
        app, name, cmds = self._tk, self._name, self._tclCommands  # pyright: ignore[reportAttributeAccessIssue,reportUnknownMemberType,reportUnknownVariableType]
        self._tk = None  # pyright: ignore[reportAttributeAccessIssue] - the original does nothing now
        _state.off_thread += 1
        if app is not None:
            ui.call_soon(_unset_variable, app, name, cmds)

    def picture_del(self: tkinter.Image) -> None:
        if not ui.installed() or ui.on_main_thread():
            image_del(self)
            return
        app, name = getattr(self, "tk", None), self.name
        self.name = None  # pyright: ignore[reportAttributeAccessIssue] - the original does nothing now
        _state.off_thread += 1
        if app is not None and name:
            ui.call_soon(_delete_picture, app, name)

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
