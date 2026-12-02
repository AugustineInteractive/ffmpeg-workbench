"""
tabs/kit/vision_gate.py - making sure the Vision pack (core/packs.py) is
ready before a tool uses it: at once when it is, after unpacking it (with
a progress window) the first time a portable copy uses it, or with a word
of explanation when this copy doesn't have it.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk

from core import packs, tasks, ui
from core.i18n import t_or
from core.scaling import px


def with_vision(parent: tk.Misc, then: Callable[[], object]) -> None:
    """Run *then* (on the Tk thread) once the Vision pack can be used."""
    state = packs.state(packs.VISION)
    if state == "missing":
        messagebox.showerror(
            t_or("vision.title", "Vision pack"),
            t_or(
                "vision.missing",
                "This copy of FFmpeg Workbench has no Vision pack (the AI models behind "
                "background removal, tracking, face effects and highlights).  Download the full "
                "app from the releases page to use this.",
            ),
            parent=parent,
        )
        return
    if state == "ready":
        packs.ensure(packs.VISION)
        then()
        return
    _Unpacking(parent, then)


class _Unpacking(tk.Toplevel):
    """The first use on a portable copy: unpacking, with a progress bar."""

    def __init__(self, parent: tk.Misc, then: Callable[[], object]) -> None:
        super().__init__(parent)
        self.title(t_or("vision.title", "Vision pack"))
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())  # type: ignore[arg-type]
        self._then = then
        tk.Label(
            self,
            text=t_or(
                "vision.unpacking",
                "Getting the AI models ready - this happens once.\nIt takes a moment.",
            ),
            justify="center",
        ).pack(padx=px(20), pady=px(14, 8))
        self.bar = ttk.Progressbar(self, length=px(320), maximum=1.0)
        self.bar.pack(padx=px(20), pady=px(0, 16))
        self.protocol("WM_DELETE_WINDOW", lambda: None)  # it finishes by itself
        tasks.submit(self._unpack, on_done=self._done, on_error=self._failed, name="UnpackVision")

    def _unpack(self) -> str | None:
        return packs.ensure(packs.VISION, progress=self._moved)

    def _moved(self, fraction: float) -> None:
        ui.call_soon(self._show, fraction)

    def _show(self, fraction: float) -> None:
        if self.winfo_exists():
            self.bar.configure(value=fraction)

    def _done(self, _folder: str | None) -> None:
        self.destroy()
        self._then()

    def _failed(self, exc: BaseException) -> None:
        self.destroy()
        messagebox.showerror(t_or("vision.title", "Vision pack"), str(exc))
