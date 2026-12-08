"""Webcam Studio's recording timer: a countdown before recording starts, and a
length after which it stops by itself (core/webcam/timer.py and the page)."""

from __future__ import annotations

import time

import pytest

from core.webcam import timer


@pytest.mark.parametrize(
    ("typed", "seconds"), [("", 0.0), (" ", 0.0), ("0", 0.0), ("90", 90.0), ("1:30", 90.0)]
)
def test_a_length_is_read_as_typed(typed, seconds):
    assert timer.parse_limit(typed) == seconds


@pytest.mark.parametrize("typed", ["soon", "-5", "1:xx", "25:00:00"])
def test_a_length_that_cant_be_read_is_explained(typed):
    with pytest.raises(ValueError, match="minutes and seconds"):
        timer.parse_limit(typed)


def test_the_time_left_counts_down_to_nothing():
    plan = timer.Timer(countdown=3, limit=10.0)
    assert timer.time_left(plan, 100.0, 104.0) == 6.0
    assert timer.time_left(plan, 100.0, 111.0) == 0.0
    assert timer.time_left(timer.Timer(), 100.0, 5000.0) is None  # no limit


def test_the_clock_never_shows_nothing_while_time_is_left():
    assert timer.clock(75.2) == "1:16"
    assert timer.clock(0.3) == "0:01"
    assert timer.clock(60.0) == "1:00"


# ── on the page (a stand-in studio: no camera or Vision pack needed) ─────────


class _Recorder:
    def finish(self) -> str:
        return "take"


class _Studio:
    instant = None
    running = False

    def __init__(self) -> None:
        self.started: list[float] = []

    def record_take(self, _folder: str, _mic: object) -> _Recorder:
        self.started.append(time.monotonic())
        return _Recorder()

    def start(self) -> None: ...

    def stop(self) -> None: ...
