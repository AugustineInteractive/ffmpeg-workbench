"""
tabs/visuals/speed_ramp/fit.py  -  the Speed Ramper's "Make it last" row

Type how long the result should be and press Fit: the constant speed is set
to match, or every point of the ramp is sped up or slowed down by the same
factor, so the curve keeps its shape and the result lasts exactly that long.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from core.i18n import t
from core.ops import speed_ramp as sr_ops
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT


class FitLength:
    """The row.  *duration* gives the source's length (0: no video yet),
    *ramp* whether the page is on the ramp, *points* the ramp's (time, speed)
    points (raising ValueError with a message), *set_speed* sets the constant
    speed, *set_speeds* the ramp's speeds (in the points' order) and *warn*
    tells the person what's wrong."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        duration: Callable[[], float],
        ramp: Callable[[], bool],
        set_speed: Callable[[float], object],
        points: Callable[[], list[tuple[float, float]]],
        set_speeds: Callable[[list[float]], object],
        warn: Callable[[str], object],
    ) -> None:
        self._duration, self._ramp, self._points = duration, ramp, points
        self._set_speed, self._set_speeds, self._warn = set_speed, set_speeds, warn
        self.frame = tk.Frame(parent)
        tk.Label(self.frame, text=t("speed_ramp.fit_label"), width=18, anchor="w").pack(side="left")
        self.length_var = tk.StringVar(value="")
        entry = tk.Entry(self.frame, textvariable=self.length_var, width=10)
        entry.pack(side="left", padx=px(6))
        entry.bind("<Return>", lambda _e: self.fit())
        tk.Button(
            self.frame,
            text=t("speed_ramp.fit_button"),
            relief="flat",
            cursor="hand2",
            command=self.fit,
        ).pack(side="left")
        tk.Label(
            self.frame, text=t("speed_ramp.fit_hint"), fg=CLR["fgdim"], font=(UI_FONT, 8)
        ).pack(side="left", padx=px(8))

    def fit(self) -> bool:
        """Set the speed(s) for the length typed; False (having said why) if it can't."""
        try:
            target = sr_ops.parse_length(self.length_var.get())
        except ValueError:
            self._warn(t("speed_ramp.fit_bad_length"))
            return False
        dur = self._duration()
        if dur <= 0:
            self._warn(t("speed_ramp.fit_no_video"))
            return False
        try:
            ramp = self._ramp()
            speeds = (
                sr_ops.fit_ramp(self._points(), dur, target)
                if ramp
                else [sr_ops.fit_speed(dur, target)]
            )
        except ValueError as exc:
            self._warn(str(exc))
            return False
        if min(speeds) < sr_ops.MIN_SPEED or max(speeds) > sr_ops.MAX_SPEED:
            self._warn(t("speed_ramp.fit_out_of_range", lo=sr_ops.MIN_SPEED, hi=sr_ops.MAX_SPEED))
            return False
        if ramp:
            self._set_speeds(speeds)
        else:
            self._set_speed(speeds[0])
        return True
