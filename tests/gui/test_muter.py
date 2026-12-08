"""The Muter on the Qt window: moments silenced, bleeped, turned down; sound removed."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _load(qt, page, path):
    page.src_row.set(path)
    page.src_row.flush()
    qt.pump(0.1)


def test_the_page_shows_its_settings(qt):
    qt.open("muter")
    texts = qt.texts("muter")
    assert "The Muter" in texts
    assert "Turn the chosen moments down (keep some sound)" in texts


def test_moments_are_added_from_the_fields_and_removed(qt):
    page = qt.open("muter")
    page.ranges.clear()
    page.span.set(1.0, 2.5)
    page.add()
    assert page.ranges == [(1.0, 2.5)] and len(page.moments) == 1
    page.span.set(3.0, None)
    page.add()
    assert any("ends" in m for m in qt.messages("warning"))
    page.removeAt(0)
    assert page.ranges == [] and page.moments == []


def test_no_moments_is_explained(qt, media):
    page = qt.open("muter")
    _load(qt, page, media["h264"])
    page.ranges.clear()
    page.mode_var.set("bleep")
    page.render()
    assert qt.messages("warning")
    page.mode_var.set("silence")


def _mean_volume(path, start, seconds):
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-ss", str(start), "-t", str(seconds), "-i", path]
    cmd += ["-vn", "-af", "volumedetect", "-f", "null", "-"]
    log = subprocess.run(cmd, check=True, capture_output=True, text=True).stderr
    return float(log.split("mean_volume:")[1].split("dB")[0])


@pytest.mark.ffmpeg
@pytest.mark.parametrize("mode", ["bleep", "remove"])
def test_muter(qt, media, tmp_path, mode):
    page = qt.open("muter")
    _load(qt, page, media["h264"])
    page.ranges.clear()
    page.add_range(1.0, 2.0)
    page.mode_var.set(mode)
    out = str(tmp_path / f"muted_{mode}.mp4")
    page.out_row.set(out)
    try:
        page.render()
        qt.wait_idle()
    finally:
        page.mode_var.set("silence")
    assert not qt.messages("error")
    assert ff.probe(out, use_cache=False).has_audio == (mode != "remove")


@pytest.mark.ffmpeg
def test_a_moment_turned_down(qt, media, tmp_path):
    page = qt.open("muter")
    _load(qt, page, media["h264"])
    page.ranges.clear()
    page.add_range(1.0, 3.0)
    page.mode_var.set("lower")
    page.level_var.set("20")
    out = str(tmp_path / "lowered.mp4")
    page.out_row.set(out)
    try:
        page.render()
        qt.wait_idle()
    finally:
        page.mode_var.set("silence")
    assert not qt.messages("error")
    inside, outside = _mean_volume(out, 1.5, 1.0), _mean_volume(out, 4.0, 1.0)
    assert inside - outside == pytest.approx(-14.0, abs=1.0)
