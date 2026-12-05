"""Text Blurrer: how much longer than it was found each box stays hidden."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from core.i18n import t
from core.ops import text_find as tf
from core.scaling import px


class TimeMargin:
    """The "Time margin" slider in *box* (row 0, beside the margin): every chosen
    box is hidden this many seconds before it was found and after it went, so
    text that fades in and out is never readable for a moment.  *duration()* is
    the video's length; *refresh()* after any change."""

    def __init__(
        self,
        box: tk.LabelFrame,
        duration: Callable[[], float],
        refresh: Callable[[], object],
    ) -> None:
        self._duration = duration
        self._refresh = refresh
        self.var = tk.DoubleVar(value=0.0)
        tk.Scale(
            box, variable=self.var, from_=0.0, to=2.0, resolution=0.1,
            orient="horizontal", length=px(150), label=t("text_blur.time_margin"),
            command=lambda _v: self._refresh(),
        ).grid(row=0, column=3, sticky="w", padx=px(10))  # fmt: skip

    def widen(self, found: tf.Found) -> tf.Found:
        """*found* hidden for the margin's seconds longer at each end."""
        return found.lengthened(float(self.var.get()), self._duration())
