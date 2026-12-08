"""gui/pages/visuals/speed_ramp/fit.py - the Speed Ramper's "Make it last" row

Type how long the result should be and press Fit: the constant speed is set
to match, or every point of the ramp is sped up or slowed down by the same
factor, so the curve keeps its shape and the result lasts exactly that long.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Slot

from core.i18n import t
from core.ops import speed_ramp as sr_ops
from gui.kit.var import StringVar


class FitLength(QObject):
    """The row.  *duration* gives the source's length (0: no video yet),
    *ramp* whether the page is on the ramp, *points* the ramp's (time, speed)
    points (raising ValueError with a message), *set_speed* sets the constant
    speed, *set_speeds* the ramp's speeds (in the points' order) and *warn*
    tells the person what's wrong."""

    page_part = True

    def __init__(
        self,
        *,
        duration: Callable[[], float],
        ramp: Callable[[], bool],
        set_speed: Callable[[float], object],
        points: Callable[[], list[tuple[float, float]]],
        set_speeds: Callable[[list[float]], object],
        warn: Callable[[str], object],
    ) -> None:
        super().__init__()
        self._duration, self._ramp, self._points = duration, ramp, points
        self._set_speed, self._set_speeds, self._warn = set_speed, set_speeds, warn
        self.length_var = StringVar("")

    def _g_length(self) -> QObject:
        return self.length_var

    length_var_qml = Property(QObject, _g_length, constant=True)  # type: ignore[assignment]

    @Slot(result=bool)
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
