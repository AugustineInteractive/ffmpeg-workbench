"""
tabs/kit/reaction_window.py - Webcam Studio's reaction mode: the video being
reacted to fills the screen while the camera records the person watching it.
Esc (or closing) stops; so does the video ending, unless it loops.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from core.i18n import t_or
from core.scaling import px
from tabs.kit.tktyped import draw_image


class ReactionWindow(tk.Toplevel):
    """*frame(size)*: PPM bytes of the newest video frame fitted in *size*
    (or b""); *me(size)*: the same for the small self-view (or None);
    *on_close*: the person stopped."""

    def __init__(
        self,
        parent: tk.Misc,
        frame: Callable[[tuple[int, int]], bytes],
        on_close: Callable[[], object],
        me: Callable[[tuple[int, int]], bytes] | None = None,
    ) -> None:
        super().__init__(parent)
        self._frame, self._me, self._on_close = frame, me, on_close
        self.configure(bg="#000000")
        self.attributes("-fullscreen", True)  # pyright: ignore[reportUnknownMemberType] - stub gap
        self.canvas = tk.Canvas(self, bg="#000000", highlightthickness=0, cursor="none")
        self.canvas.pack(fill="both", expand=True)
        self._photo: tk.PhotoImage | None = None
        self._small: tk.PhotoImage | None = None
        self._job: str | None = None
        self._closed = False
        self.bind("<Escape>", lambda _e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.focus_force()
        self._hint = self.canvas.create_text(
            px(20), px(20), anchor="nw", fill="#FFFFFF", font=("TkDefaultFont", 14, "bold"),
            text=t_or("webcam.react_hint", "● Recording your reaction - press Esc to stop"),
        )  # fmt: skip
        self.after(4000, lambda: self.canvas.itemconfigure(self._hint, state="hidden"))
        self._tick()

    def _tick(self) -> None:
        if self._closed:
            return
        w, h = max(2, self.winfo_width()), max(2, self.winfo_height())
        data = self._frame((w, h))
        if data:
            try:
                self._photo = tk.PhotoImage(master=self, data=data, format="ppm")
            except tk.TclError:
                self._photo = None
            if self._photo is not None:
                self.canvas.delete("frame")
                draw_image(self.canvas, w // 2, h // 2, self._photo, tags="frame")
                self.canvas.tag_lower("frame")
        self._draw_me(w, h)
        self._job = self.after(30, self._tick)

    def _draw_me(self, w: int, h: int) -> None:
        if self._me is None:
            return
        data = self._me((w // 5, h // 5))
        if not data:
            return
        try:
            self._small = tk.PhotoImage(master=self, data=data, format="ppm")
        except tk.TclError:
            return
        self.canvas.delete("me")
        draw_image(self.canvas, w - px(16), h - px(16), self._small, anchor="se", tags="me")

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._job is not None:
            self.after_cancel(self._job)
        self.destroy()
        self._on_close()
