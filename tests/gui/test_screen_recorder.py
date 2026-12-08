"""Screen Recorder on the Qt window: its settings, what it explains, a
countdown before recording (then gone), Stop calling it off, the window
hidden while it records, an area picked on screen."""

from __future__ import annotations

import os
import time

import pytest

from core import ffmpeg as ff
from core import recorder

pytestmark = [pytest.mark.qt]


def _stand_in(out: str) -> list[str]:
    """A one-second "recording" (a test picture), for the recorder to run."""
    src = ["-re", "-f", "lavfi", "-i", "testsrc2=s=160x120:r=10"]  # as long as it says
    return [ff.ffmpeg_path(), "-hide_banner", "-y", *src, "-t", "1", "-pix_fmt", "yuv420p", out]


@pytest.fixture
def page(qt):
    p = qt.open("screen_recorder")
    yield p
    p.before.countdown.set("0")
    p.before.hide.set(False)
    p.tab = 0
    p.sources.mode.set("desktop")
    p.autostop.on.set(False)


def test_the_page_shows_its_settings(qt, page):
    page.tab = 1
    qt.pump(0.05)
    texts = qt.texts("screen_recorder")
    assert "QUICK RECORD (FULL SCREEN)" in texts and "START STUDIO RECORDING" in texts
    assert "Capture Mouse Cursor" in texts and "Enable global start/stop hotkey" in texts
    assert page.video.vcodec.value == "auto" and page.video.crf.get() == 18


def test_what_cant_be_used_is_explained(qt, page):
    page.autostop.on.set(True)
    page.autostop.mm.set("five")
    page.start_pro()
    assert "whole numbers" in qt.messages("warning")[-1]
    page.autostop.on.set(False)
    page.sources.mode.set("window")
    page.sources.window_title.set("")
    page.start_pro()
    assert "Pick a window" in qt.messages("error")[-1]
    assert page.rec.proc is None


def test_a_small_area_is_refused_and_an_area_is_remembered(qt, page):
    page.areaPicked("simple", 10, 10, 8, 40)
    assert "larger area" in qt.messages("warning")[-1]
    page.areaPicked("advanced", 100, 50, 641, 361)  # sizes are made even
    assert page.sources.region == (100, 50, 640, 360)
    assert page.sources.hasRegion and "640×360" in page.sources.regionText
    page.sources.reset_area()
    assert page.sources.region is None and not page.sources.hasRegion


@pytest.mark.parametrize(("typed", "seconds"), [("", 0), ("0", 0), (" 3 ", 3), ("60", 60)])
def test_a_countdown_is_read(typed, seconds):
    assert recorder.countdown(typed) == seconds


@pytest.mark.ffmpeg
def test_the_countdown_then_the_recording_with_the_window_hidden(qt, page, tmp_path, monkeypatch):
    shown: list[tuple[str, float]] = []  # (what was done to the window, when)
    monkeypatch.setattr(page, "_hide_window", lambda: shown.append(("hidden", time.monotonic())))
    monkeypatch.setattr(page, "_show_window", lambda: shown.append(("back", time.monotonic())))
    page.rec._window = page.rec._window._replace(hide=page._hide_window, show=page._show_window)
    began: list[float] = []
    real_go = page.rec._go
    monkeypatch.setattr(page.rec, "_go", lambda *a: (began.append(time.monotonic()), real_go(*a)))
    page.before.countdown.set("2")
    page.before.hide.set(True)
    out = str(tmp_path / "recording.mp4")
    asked = time.monotonic()
    page.rec.start(_stand_in(out), out, "Test")
    assert page.rec.counting and page.rec.countLeft == 2 and page.rec.proc is None
    assert page.rec.canStop  # Stop calls it off
    qt.wait_for(lambda: bool(began), 6)
    assert began[0] - asked >= 1.85  # (Qt timers may be 5% early)
    assert not page.rec.counting  # gone before recording starts
    assert page.rec.isRecording
    qt.wait_for(lambda: len(shown) == 2, 20)
    assert [what for what, _at in shown] == ["hidden", "back"]  # back to show how it went
    assert shown[1][1] - shown[0][1] >= 0.5  # hidden while it recorded (about 1 s)
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.duration == pytest.approx(1.0, abs=0.3)
    assert not qt.messages("error")
    assert "Saved" in page.log.text


@pytest.mark.ffmpeg
def test_stop_during_the_countdown_calls_it_off(qt, page, tmp_path):
    page.before.countdown.set("3")
    out = str(tmp_path / "never.mp4")
    page.rec.start(_stand_in(out), out, "Test")
    qt.pump(0.5)
    page.stop()
    assert page.rec.bubble is None and not page.rec.canStop and not page.rec.counting
    qt.pump(3.2)
    assert page.rec.proc is None and not os.path.exists(out)


def test_a_countdown_that_cant_be_read_starts_nothing(qt, page, tmp_path):
    page.before.countdown.set("a few")
    page.rec.start(["true"], str(tmp_path / "x.mp4"), "Test")
    assert qt.messages("warning") and page.rec.proc is None and page.rec.bubble is None
