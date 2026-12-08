"""Waveform Editor on the Qt window."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from tests.test_audio_b_146 import levels

pytestmark = [pytest.mark.qt]


def _loaded(qt, path):
    page = qt.open("waveform")
    page.src_row.set(path)
    page.src_row.flush()
    qt.wait_for(lambda: bool(page.view.peaks) and page.file_path == path, 60)
    return page


def _select(page, start, end):
    page.view.mark_in, page.view.mark_out = start, end
    page._sync_marks()


def test_the_page_shows_its_settings(qt):
    qt.open("waveform")
    texts = qt.texts("waveform")
    assert "Waveform Editor" in texts and "Mute Selection" in texts and "Play selection" in texts


def test_no_regions_is_explained(qt, media):
    page = _loaded(qt, media["h264"])
    page.clearRegions()
    page.render()
    assert qt.messages("warning") and not page.job.busy


@pytest.mark.ffmpeg
def test_the_view_follows_the_mouse(qt, media):
    page = _loaded(qt, media["h264"])
    v = page.view
    assert len(v.columns(800)) == 800 and max(v.columns(800)) > 0.01
    v.press(200, 1000)
    v.drag(500, 1000)
    v.release(500, 1000)
    assert v.mark_in == pytest.approx(1.2, abs=0.05) and v.mark_out == pytest.approx(3.0, abs=0.05)
    assert page._in_var.get().endswith("01.20") and page.selection == "1.80s"
    v.shiftClick(100, 1000)  # Out before In: they swap
    assert v.mark_in == pytest.approx(0.6, abs=0.05) and v.mark_out == pytest.approx(1.2, abs=0.05)
    v.wheel(500, 1000, 1, False)  # zoom in around the middle
    a, b = v.span
    assert b - a < 6.0 and a < 3.0 < b
    v.zoomAll()
    assert v.span == (0.0, page.duration)
    page._in_var.set("2")
    page._out_var_t.set("1")
    page.typedMarks()
    assert (v.mark_in, v.mark_out) == (1.0, 2.0)


@pytest.mark.ffmpeg
def test_a_region_needs_a_selection_and_a_sensible_amount(qt, media):
    page = _loaded(qt, media["h264"])
    page.clearRegions()
    _select(page, 1.0, 1.0)
    page.addRegion("mute")
    assert qt.messages("warning")
    qt.reset()
    _select(page, 1.0, 2.0)
    page._vol_adj.set("50")
    try:
        page.addRegion("boost")
    finally:
        page._vol_adj.set("6")
    assert qt.messages("warning") and page.regionLines == []
    page.addRegion("boost")
    assert page.regionLines[0].endswith("[BOOST +6 dB]")
    page.removeRegion(0)
    assert page.regionLines == []


def _peak(path):
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0"]
    r = subprocess.run(
        [*cmd, "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True
    )
    return float(r.stderr.split("max_volume:")[1].split("dB")[0])


@pytest.mark.ffmpeg
def test_a_muted_region_is_exported_and_a_new_file_clears_them(qt, media, tmp_path):
    page = _loaded(qt, media["h264"])
    page.clearRegions()
    _select(page, 0.5, 1.5)
    page.addRegion("mute")
    page._export_mode.set("audio")
    out = str(tmp_path / "wave.wav")
    page.out_row.set(out)
    try:
        page.render()
        qt.wait_idle()
    finally:
        page._export_mode.set("video")
    assert not qt.messages("error") and not qt.messages("warning")
    seg = str(tmp_path / "muted_part.wav")
    cmd = [ff.ffmpeg_path(), "-y", "-loglevel", "error", "-ss", "0.6", "-t", "0.8", "-i", out, seg]
    subprocess.run(cmd, check=True)
    assert _peak(seg) < -60
    _loaded(qt, media["mp3"])
    assert page._regions == []


@pytest.mark.ffmpeg
def test_bleep_and_play_the_selection(qt, media, tmp_path, monkeypatch):
    from core import hardware, proc

    page = _loaded(qt, media["h264"])
    page.clearRegions()
    _select(page, 2.0, 3.0)
    page.addRegion("bleep")
    assert page._regions == [(2.0, 3.0, "bleep", 0.0)]

    played = []

    def launch(path):
        played.append(path)
        return proc.spawn(["sleep", "30"])  # a player that plays until stopped

    monkeypatch.setattr(hardware, "launch_preview", launch)
    _select(page, 1.5, 3.5)
    page.playSelection()
    qt.wait_for(lambda: bool(played), 60)
    qt.pump(0.2)
    assert 1.5 <= page.view.head <= 3.5  # the playhead follows what's heard
    page.stop_preview()
    assert page.view.head == -1.0
    assert ff.probe(played[0], use_cache=False).duration == pytest.approx(2.0, abs=0.05)
    beep = levels(played[0], 0.25, pre="bandpass=f=1000:w=50,bandpass=f=1000:w=50")
    assert min(beep[3:5]) > max(beep[0:2]) + 30
    page.clearRegions()
