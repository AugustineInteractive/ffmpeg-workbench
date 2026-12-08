"""
core/webcam/timer.py - Webcam Studio's recording timer: a countdown before the
recording starts, and a length after which it stops by itself.

Plain values and functions (no window code): the page asks, every moment, how long is
left, and stops the recording when nothing is.
"""

from __future__ import annotations

from dataclasses import dataclass

from core.timecode import Timecode

#: the countdowns offered (seconds; 0: start straight away)
COUNTDOWNS = (0, 3, 5, 10)
#: the longest recording a limit may ask for (a day)
LONGEST = 24 * 3600.0


@dataclass(frozen=True, slots=True)
class Timer:
    """*countdown* seconds before a recording starts; it stops by itself after
    *limit* seconds (0: when it's stopped)."""

    countdown: int = 0
    limit: float = 0.0


def parse_limit(text: str) -> float:
    """A length as typed - seconds ("90"), or minutes and seconds ("1:30") - in
    seconds; empty or 0 means no limit.  ValueError (a sentence) when it can't
    be read."""
    text = text.strip()
    if not text:
        return 0.0
    try:
        seconds = Timecode.parse(text).seconds
    except ValueError:
        seconds = -1.0
    if not 0 <= seconds <= LONGEST:
        raise ValueError(
            f'"{text}" isn\'t a length: type seconds (90) or minutes and seconds (1:30).'
        )
    return round(seconds, 3)


def time_left(timer: Timer, started: float, now: float) -> float | None:
    """Seconds of recording left at *now* for one that began at *started*
    (None: no limit; 0: time to stop)."""
    if timer.limit <= 0:
        return None
    return max(0.0, timer.limit - (now - started))


def clock(seconds: float) -> str:
    """75.2 -> "1:16" (whole seconds, rounded up: a countdown never shows 0:00
    while there is time left)."""
    whole = int(-(-seconds // 1))
    return f"{whole // 60}:{whole % 60:02d}"
