"""
tabs/kit/countdown.py - a small window that counts down and then does
something, unless the person presses Cancel (or closes it) first.

Used before the app quits, or the computer sleeps or shuts down, when the
render queue finishes (shell/queue_watch.py).
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from core.i18n import t
from core.scaling import px
from core.skins import UI_FONT


class Countdown:
    """Counts *seconds* down in its own window, then calls *on_done*.  Cancel,
    Escape or closing the window call *on_cancel* instead; so does *keep_going*
    turning False (checked every second)."""

    def __init__(
        self,
        root: tk.Misc,
        *,
        title: str,
        message: Callable[[int], str],
        now_label: str,
        seconds: int,
        on_done: Callable[[], object],
        on_cancel: Callable[[], object],
        keep_going: Callable[[], bool] = lambda: True,
    ) -> None:
        self._message = message
        self._left = max(0, seconds)
        self._on_done, self._on_cancel, self._keep_going = on_done, on_cancel, keep_going
        self._after: str | None = None
        self.win = tk.Toplevel(root)
        self.win.title(title)
        self.win.resizable(False, False)
        self.win.protocol("WM_DELETE_WINDOW", self.cancel)
        self.text = tk.Label(
            self.win, text="", font=(UI_FONT, 11), wraplength=px(420), justify="left"
        )
        self.text.pack(fill="x", padx=px(18), pady=px(16, 10))
        row = ttk.Frame(self.win)
        row.pack(fill="x", padx=px(18), pady=px(0, 14))
        self.cancel_button = ttk.Button(row, text=t("btn.cancel"), command=self.cancel)
        self.cancel_button.pack(side="right")
        ttk.Button(row, text=now_label, command=self.finish).pack(side="right", padx=px(0, 8))
        self.win.bind("<Escape>", lambda _e: self.cancel())
        # seen even when the app is behind other windows
        self.win.attributes("-topmost", True)  # pyright: ignore[reportUnknownMemberType] - stub gap
        self.win.bind("<Return>", lambda _e: self.cancel())
        self.cancel_button.focus_set()  # Enter or Space cancels, never acts
        self._centre_on(root)
        self._tick()

    def _centre_on(self, root: tk.Misc) -> None:
        """Over the middle of the app's window (where the eye already is)."""
        self.win.update_idletasks()
        top = root.winfo_toplevel()
        x = top.winfo_rootx() + (top.winfo_width() - self.win.winfo_reqwidth()) // 2
        y = top.winfo_rooty() + (top.winfo_height() - self.win.winfo_reqheight()) // 3
        self.win.geometry(f"+{max(0, x)}+{max(0, y)}")

    @property
    def seconds_left(self) -> int:
        return self._left

    def _tick(self) -> None:
        if not self._keep_going():
            self.cancel()
            return
        if self._left <= 0:
            self.finish()
            return
        self.text.config(text=self._message(self._left))
        self._left -= 1
        self._after = self.win.after(1000, self._tick)

    def _close(self) -> bool:
        """Close the window; False if it was already closed."""
        if self._after is not None:
            self.win.after_cancel(self._after)
            self._after = None
        try:
            if not self.win.winfo_exists():
                return False
            self.win.destroy()
        except tk.TclError:
            return False
        return True

    def finish(self) -> None:
        """Do it now."""
        if self._close():
            self._on_done()

    def cancel(self) -> None:
        if self._close():
            self._on_cancel()
