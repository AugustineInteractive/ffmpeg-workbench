"""gui/pages/visuals/speed_ramp/curve.py - the Speed Ramper's curve, as the QML
draws it: speed (on a doubling scale) against the source's time, the points
marked; every position a fraction of the graph (0..1, y down)."""

from __future__ import annotations

import math
from collections.abc import Sequence

from core.ops import speed_ramp as sr_ops

REFERENCES = (0.25, 0.5, 1, 2, 4, 8)


def y_of(speed: float) -> float:
    lo, hi = math.log2(sr_ops.MIN_SPEED), math.log2(sr_ops.MAX_SPEED)
    return 1.0 - (math.log2(speed) - lo) / (hi - lo)


def curve(pts: Sequence[sr_ops.Point], dur: float, steps: int = 200) -> dict[str, object]:
    """{"line": [[x, y]...], "marks": [[x, y]...], "refs": [[label, y]...]}"""
    line = [[i / steps, y_of(sr_ops.speed_at(pts, dur * i / steps))] for i in range(steps + 1)]
    marks = [[tm / dur, y_of(sp)] for tm, sp in pts]
    refs = [[f"{ref:g}×", y_of(ref)] for ref in REFERENCES]
    return {"line": line, "marks": marks, "refs": refs}
