"""gui/kit/dialogs.py - choosing files, and asking or telling the person something.

File dialogs are the system's own (Qt picks the desktop's chooser on Linux, the
Windows one on Windows); each kind of file starts in the folder that kind was
last opened from (core/filekinds.py).

Messages look like the rest of the app (a QML pop-up, gui/qml/MessageBox.qml)
but are asked the way the Tk pages asked them - ``if askyesno(title, text):`` -
so page logic ports unchanged: the call waits, with the window still drawing,
until the person answers.

Tests (and the command line, with no window) set :data:`handler` to answer
instead: it gets (kind, title, text, buttons) and returns the button's index.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from typing import Any

from PySide6.QtCore import QEventLoop, QObject, Signal, Slot
from PySide6.QtWidgets import QFileDialog

from core import filekinds, outputs
from core.i18n import t, t_or

#: answers instead of a person: fn(kind, title, text, buttons) -> index of the button
Handler = Callable[[str, str, str, Sequence[str]], int]
handler: Handler | None = None
#: what was asked (kind, title, text), newest last - for tests
asked: list[tuple[str, str, str]] = []

#: paths the person chose in a save dialog (the dialog already asked about replacing)
_confirmed: set[str] = set()


class Messages(QObject):
    """The window's side of a message: QML shows it, then calls :meth:`answer`."""

    request = Signal(str, str, str, list)  # kind, title, text, buttons
    #: an answer to type: (title, text, the text it starts with)
    textRequest = Signal(str, str, str)

    def __init__(self) -> None:
        super().__init__()
        self._loop: QEventLoop | None = None
        self._answer = -1
        self._typed = ""
        self.shown = False  # a window is listening (set by the shell)

    def ask(self, kind: str, title: str, text: str, buttons: Sequence[str]) -> int:
        self._answer = -1
        loop = self._loop = QEventLoop()
        self.request.emit(kind, title, text, list(buttons))
        loop.exec()
        self._loop = None
        return self._answer

    def ask_text(self, title: str, text: str, initial: str) -> str | None:
        self._answer, self._typed = -1, ""
        loop = self._loop = QEventLoop()
        self.textRequest.emit(title, text, initial)
        loop.exec()
        self._loop = None
        return self._typed if self._answer == 0 else None

    @Slot(int, str)
    def answerText(self, index: int, typed: str) -> None:
        self._typed = typed
        self.answer(index)

    @Slot(int)
    def answer(self, index: int) -> None:
        self._answer = index
        if self._loop is not None:
            self._loop.quit()


messages = Messages()


def _ask(kind: str, title: str, text: str, buttons: Sequence[str], cancel: int) -> int:
    asked.append((kind, title, text))
    del asked[:-50]
    if handler is not None:
        return handler(kind, title, text, buttons)
    if not messages.shown:
        return cancel
    answer = messages.ask(kind, title, text, buttons)
    return cancel if answer < 0 else answer


def _ok() -> str:
    return t_or("btn.ok", "OK")


def showinfo(title: str, text: str, **_kw: Any) -> None:
    _ask("info", title, text, [_ok()], 0)


def showwarning(title: str, text: str, **_kw: Any) -> None:
    _ask("warning", title, text, [_ok()], 0)


def showerror(title: str, text: str, **_kw: Any) -> None:
    _ask("error", title, text, [_ok()], 0)


def askyesno(title: str, text: str, **_kw: Any) -> bool:
    return _ask("question", title, text, [t_or("btn.yes", "Yes"), t_or("btn.no", "No")], 1) == 0


def askokcancel(title: str, text: str, **_kw: Any) -> bool:
    return _ask("question", title, text, [_ok(), t_or("btn.cancel", "Cancel")], 1) == 0


def askyesnocancel(title: str, text: str, **_kw: Any) -> bool | None:
    buttons = [t_or("btn.yes", "Yes"), t_or("btn.no", "No"), t_or("btn.cancel", "Cancel")]
    return {0: True, 1: False}.get(_ask("question", title, text, buttons, 2))


#: answers a typed question instead of a person: fn(title, text, initial) -> str | None
text_handler: Callable[[str, str, str], str | None] | None = None


def askstring(title: str, text: str, initialvalue: str = "", **_kw: Any) -> str | None:
    """A line to type (None when cancelled)."""
    asked.append(("input", title, text))
    if text_handler is not None:
        return text_handler(title, text, initialvalue)
    if handler is not None:
        return initialvalue if handler("input", title, text, [_ok()]) == 0 else None
    if not messages.shown:
        return None
    return messages.ask_text(title, text, initialvalue)


def choose(title: str, text: str, buttons: Sequence[str], *, kind: str = "question") -> int:
    """Any set of answers; the index of the one chosen (-1: closed)."""
    return _ask(kind, title, text, buttons, -1)


# ── files ────────────────────────────────────────────────────────────────────

#: picks instead of the file dialog, for tests: fn(what, kind) -> path(s)
picker: Callable[[str, str], Any] | None = None


def _start(kind: str, initial: str = "") -> str:
    if initial and os.path.isdir(initial):
        return initial
    if initial and os.path.isdir(os.path.dirname(initial)):
        return initial
    return filekinds.last_dir(kind)


def ask_open(kind: str = "media", title: str = "", initial: str = "") -> str:
    """One file of *kind* ("" if cancelled)."""
    if picker is not None:
        return str(picker("open", kind) or "")
    path, _ = QFileDialog.getOpenFileName(
        None,
        title or t("btn.browse"),
        _start(kind, initial),
        ";;".join(filekinds.name_filters(kind)),
    )
    filekinds.remember(kind, path)
    return path


def ask_open_many(kind: str = "media", title: str = "") -> list[str]:
    if picker is not None:
        return list(picker("open_many", kind) or [])
    paths, _ = QFileDialog.getOpenFileNames(
        None, title or t("btn.browse"), _start(kind), ";;".join(filekinds.name_filters(kind))
    )
    if paths:
        filekinds.remember(kind, paths[0])
    return list(paths)


def ask_save(
    default_name: str = "", kind: str = "video", defaultextension: str = "", title: str = ""
) -> str:
    """Where to save ("" if cancelled); the system dialog asks about replacing."""
    if picker is not None:
        return str(picker("save", kind) or "")
    start = (
        default_name if os.path.isabs(default_name) else os.path.join(_start(kind), default_name)
    )
    path, _ = QFileDialog.getSaveFileName(
        None, title or t("common.save_as"), start, ";;".join(filekinds.name_filters(kind))
    )
    if path and defaultextension and not os.path.splitext(path)[1]:
        path += defaultextension
    if path:
        _confirmed.add(os.path.abspath(path))
        filekinds.remember(kind, path)
    return path


def ask_directory(title: str = "", initial: str = "") -> str:
    if picker is not None:
        return str(picker("folder", "folder") or "")
    path = QFileDialog.getExistingDirectory(
        None, title or t("btn.browse"), _start("folder", initial)
    )
    filekinds.remember("folder", path)
    return path


def was_confirmed(path: str) -> bool:
    return bool(path) and os.path.abspath(path) in _confirmed


def ask_overwrite(existing: str, alternative: str, **_kw: Any) -> bool | None:
    """core.outputs' "file already exists" question: True = replace it, False =
    save as *alternative*, None = don't go ahead."""
    return askyesnocancel(
        t("dialogs.file_already_exists"),
        t(
            "dialogs.existing_already_exists_yes_overwrite_it_no",
            existing=os.path.basename(existing),
            alternative=os.path.basename(alternative),
        ),
    )


def confirm_output(out: str, inputs: Sequence[str] = (), default_ext: str = ".mp4") -> str | None:
    """*out* checked before a render: the path to write (perhaps renamed, so nothing
    is overwritten unasked), or None when it shouldn't go ahead (already said why)."""
    policy = "overwrite" if was_confirmed(out) else None
    try:
        return outputs.resolve_output(
            out, [i for i in inputs if i], default_ext=default_ext, policy=policy, ask=ask_overwrite
        )
    except outputs.OutputRejected as exc:
        if str(exc):
            showwarning(t("common.warning"), str(exc))
        return None
