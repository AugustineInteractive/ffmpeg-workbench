"""Screen Recorder: a countdown before recording (on screen, then gone), Stop
calling it off, and the window hidden while it records."""

from __future__ import annotations

import os
import time

import pytest

from core import ffmpeg as ff
from core import recorder

pytestmark = pytest.mark.gui


@pytest.mark.parametrize(("typed", "seconds"), [("", 0), ("0", 0), (" 3 ", 3), ("60", 60)])
def test_a_countdown_is_read(typed, seconds):
    assert recorder.countdown(typed) == seconds


@pytest.mark.parametrize("typed", ["soon", "-3", "2.5", "61"])
def test_a_countdown_that_cant_be_read_is_explained(typed):
    with pytest.raises(ValueError, match="0 to 60 seconds"):
        recorder.countdown(typed)


def _stand_in(out: str) -> list[str]:
    """A one-second "recording" (a test picture), for the recorder to run."""
    src = ["-re", "-f", "lavfi", "-i", "testsrc2=s=160x120:r=10"]  # as long as it says
    return [ff.ffmpeg_path(), "-hide_banner", "-y", *src, "-t", "1", "-pix_fmt", "yuv420p", out]


@pytest.fixture
def page(ui):
    tab = ui.open("screen_recorder")
    yield tab
    tab.before.countdown.set("0")
    tab.before.hide.set(False)


@pytest.mark.ffmpeg
def test_the_countdown_then_the_recording_with_the_window_hidden(ui, page, outdir, monkeypatch):
    window = page.winfo_toplevel()
    shown: list[tuple[str, float]] = []  # (what was done to the window, when)
    monkeypatch.setattr(window, "iconify", lambda: shown.append(("hidden", time.monotonic())))
    monkeypatch.setattr(window, "deiconify", lambda: shown.append(("back", time.monotonic())))
    began: list[float] = []
    real_go = page.rec._go
    monkeypatch.setattr(page.rec, "_go", lambda *a: (began.append(time.monotonic()), real_go(*a)))
    page.before.countdown.set("2")
    page.before.hide.set(True)
    out = str(outdir / "recording.mp4")
    asked = time.monotonic()
    page.rec.start(_stand_in(out), out, "Test")
    bubble = page.rec.bubble
    assert bubble is not None and page.rec.proc is None
    assert bubble.label.cget("text") == "2" and bubble.win.winfo_exists()
    assert str(page.btn_stop.cget("state")) == "normal"  # Stop calls it off
    ui.wait_for(lambda: bool(began), 6)
    assert began[0] - asked >= 1.9
    assert not bubble.win.winfo_exists()  # gone before recording starts
    ui.wait_for(lambda: len(shown) == 2, 20)
    assert [what for what, _at in shown] == ["hidden", "back"]  # back to show how it went
    assert shown[1][1] - shown[0][1] >= 0.5  # hidden while it recorded (about 1 s)
    assert os.path.getsize(out) > 1024
    assert not ui.dialogs.errors()


@pytest.mark.ffmpeg
def test_stop_during_the_countdown_calls_it_off(ui, page, outdir):
    page.before.countdown.set("3")
    out = str(outdir / "never.mp4")
    page.rec.start(_stand_in(out), out, "Test")
    ui.pump(0.5)
    page.stop()
    assert page.rec.bubble is None and str(page.btn_stop.cget("state")) == "disabled"
    ui.pump(3.2)
    assert page.rec.proc is None and not os.path.exists(out)


def test_a_countdown_that_cant_be_read_starts_nothing(ui, page, outdir):
    page.before.countdown.set("a few")
    page.rec.start(["true"], str(outdir / "x.mp4"), "Test")
    assert ui.dialogs.warnings() and page.rec.proc is None and page.rec.bubble is None
