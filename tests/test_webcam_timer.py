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


@pytest.fixture
def studio_page(ui, monkeypatch):
    tab = ui.open("Webcam Studio")
    studio = _Studio()
    monkeypatch.setattr(tab, "studio", studio)
    ready: list[float] = []
    monkeypatch.setattr(tab.takes, "_take_ready", lambda _take: ready.append(time.monotonic()))
    yield tab, studio, ready
    tab.record_timer.countdown_var.set("0")
    tab.record_timer.limit_var.set("")


@pytest.mark.gui
def test_a_countdown_then_a_recording_that_stops_by_itself(ui, studio_page):
    tab, studio, ready = studio_page
    tab.record_timer.countdown_var.set("3")
    tab.record_timer.limit_var.set("1")
    asked = time.monotonic()
    tab.btn_record.invoke()
    assert "3" in tab.btn_record.cget("text") and not studio.started
    ui.wait_for(lambda: bool(studio.started), 8)
    assert studio.started[0] - asked >= 2.9  # after the countdown
    ui.pump(0.3)
    assert "left" in tab.btn_record.cget("text")
    ui.wait_for(lambda: bool(ready), 6)
    assert ready[0] - studio.started[0] == pytest.approx(1.0, abs=0.4)
    assert tab.takes.recording is None and tab.btn_record.cget("text") == "● Record"


@pytest.mark.gui
def test_pressing_record_again_during_the_countdown_calls_it_off(ui, studio_page):
    tab, studio, _ready = studio_page
    tab.record_timer.countdown_var.set("3")
    tab.btn_record.invoke()
    ui.pump(0.5)
    tab.btn_record.invoke()
    assert tab.btn_record.cget("text") == "● Record"
    ui.pump(3.2)
    assert not studio.started


@pytest.mark.gui
def test_a_length_that_cant_be_read_is_said_and_nothing_starts(ui, studio_page):
    tab, studio, _ready = studio_page
    tab.record_timer.limit_var.set("a while")
    tab.btn_record.invoke()
    assert ui.dialogs.warnings() and not studio.started
