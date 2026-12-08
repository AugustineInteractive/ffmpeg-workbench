"""
core/ops/splicer.py - what the Splicer's segment times mean (gui/pages/cutting/splicer/);
the join itself is core/concat.py.

Pure functions: values in, values out - no widgets, no window.
"""

from __future__ import annotations

from core import ffmpeg as ff


def segment_length(start: str, end: str) -> float | None:
    """Seconds from *start* to *end* as typed (12.5, 01:23.4 or 1:02:03); None
    when either isn't a time or the end isn't after the start."""
    try:
        length = ff.parse_time(end) - ff.parse_time(start)
    except ValueError:
        return None
    return length if length > 0 else None


def following_part(end: str, duration: float) -> tuple[float, float]:
    """(start, end) of the part of a clip after a segment ending at *end*: from
    there to the clip's end - or the whole clip when the segment already
    reaches the end (or its end can't be read)."""
    try:
        at = ff.parse_time(end)
    except ValueError:
        at = duration
    if at < 0 or at >= duration - 0.04:
        return 0.0, duration
    return at, duration
