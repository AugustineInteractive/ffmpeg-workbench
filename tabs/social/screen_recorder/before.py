"""Screen Recorder: what happens before a recording starts - a countdown (shown
big in the middle of the screen, gone before recording begins), and hiding
the app's window while it records so it isn't in the video."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import NamedTuple

from core import recorder
from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT, add_tooltip


class Before(NamedTuple):
    """*countdown* seconds before recording; *hide* the window while it records."""

    countdown: int = 0
    hide: bool = False


class BeforePanel:
    """The row under Stop (both tabs): count down [3] s, hide this window."""

    def __init__(self, parent: tk.Misc) -> None:
        row = tk.Frame(parent, bg=CLR["bg"])
        row.pack(pady=px(6, 0))
        tk.Label(
            row, text=t("screen_recorder.count_down"), bg=CLR["bg"], fg=CLR["fg"], font=(UI_FONT, 9)
        ).pack(side="left")
        self.countdown = tk.StringVar(value="0")
        ttk.Combobox(
            row, textvariable=self.countdown, values=[str(s) for s in recorder.COUNTDOWNS], width=3
        ).pack(side="left", padx=px(4, 2))
        tk.Label(row, text="s", bg=CLR["bg"], fg=CLR["fgdim"], font=(UI_FONT, 9)).pack(side="left")
        self.hide = tk.BooleanVar(value=False)
        tick = tk.Checkbutton(
            row,
            text=t("screen_recorder.hide_this_window"),
            variable=self.hide,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["panel"],
            font=(UI_FONT, 9),
        )
        tick.pack(side="left", padx=px(14, 0))
        add_tooltip(tick, t("screen_recorder.hide_this_window_tip"))

    def value(self) -> Before:
        """ValueError (a sentence) when the countdown can't be read."""
        return Before(recorder.countdown(self.countdown.get()), self.hide.get())


class CountdownBubble:
    """A big number in the middle of the screen, above every window, counting
    down to 0; then *done()*.  ``cancel()`` takes it away without calling it."""

    def __init__(self, master: tk.Misc, seconds: int, done: Callable[[], object]) -> None:
        self._master = master
        self._done = done
        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)  # pyright: ignore[reportUnknownMemberType] - stub gap
        self.win.configure(bg="#000000")
        self.label = tk.Label(
            self.win, text="", font=(UI_FONT, 64, "bold"), bg="#000000", fg="#FFFFFF", width=3
        )
        self.label.pack(padx=px(20), pady=px(10))
        self.win.update_idletasks()
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        x = (self.win.winfo_screenwidth() - w) // 2
        y = (self.win.winfo_screenheight() - h) // 2
        self.win.geometry(f"+{x}+{y}")
        self._job: str | None = None
        self._tick(seconds)

    def _tick(self, left: int) -> None:
        if left <= 0:
            self.win.destroy()
            # a moment for the desktop to redraw where it was: it mustn't be recorded
            self._job = self._master.after(150, self._finish)
            return
        self.label.config(text=str(left))
        self._job = self._master.after(1000, self._tick, left - 1)

    def _finish(self) -> None:
        self._job = None
        self._done()

    def cancel(self) -> None:
        if self._job is not None:
            self._master.after_cancel(self._job)
            self._job = None
        if self.win.winfo_exists():
            self.win.destroy()

    @property
    def counting(self) -> bool:
        return self._job is not None
