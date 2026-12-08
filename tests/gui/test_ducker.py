"""Music Ducker on the Qt window."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from tests.test_audio_b_146 import levels

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("ducker")
    texts = qt.texts("ducker")
    assert "Music Ducker" in texts and "Music starts at" in texts


def test_a_preset_sets_the_numbers(qt):
    from core.i18n import t

    page = qt.open("ducker")
    page._preset_var.set(t("ducker.aggressive_speech"))
    assert page._ratio.get() == 15 and page._attack.get() == "5"
    page._preset_var.set(t("ducker.standard_youtube"))
    assert page._ratio.get() == 8


def test_a_bad_fade_is_said(qt, media):
    page = qt.open("ducker")
    page._src_var.set(media["h264"])
    page._music_var.set(media["mp3"])
    page.timing.fade_in.set("soon")
    try:
        page.render()
    finally:
        page.timing.fade_in.set("0")
    assert any("Fade in" in m for m in qt.messages("warning"))
    assert not page.job.busy


def test_no_music_is_said(qt, media):
    page = qt.open("ducker")
    page._src_var.set(media["h264"])
    page._music_var.set("")
    page.render()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_the_music_is_ducked_and_stays_stereo(qt, media, tmp_path):
    page = qt.open("ducker")
    page._src_var.set(media["h264"])
    page._music_var.set(media["mp3"])
    out = str(tmp_path / "ducked.mp4")
    page._out_var.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.require_audio().channels == 2
    assert info.duration == pytest.approx(ff.duration_of(media["h264"]), abs=0.15)


@pytest.mark.ffmpeg
def test_the_music_starts_later_and_fades(qt, media, tmp_path):
    music = str(tmp_path / "intro_then_song.wav")
    graph = "sine=1000:d=2[a];sine=220:d=8[b];[a][b]concat=n=2:v=0:a=1"
    cmd = [ff.ffmpeg_path(), "-loglevel", "error", "-y", "-f", "lavfi", "-i", graph, music]
    subprocess.run(cmd, check=True)
    page = qt.open("ducker")
    page._src_var.set(media["h264"])
    page._music_var.set(music)
    page._normalize.set(False)
    page.timing.start.set(2.0)
    page.timing.fade_in.set("1.5")
    page.timing.fade_out.set("1.5")
    out = str(tmp_path / "ducked_faded.mp4")
    page._out_var.set(out)
    try:
        page.render()
        qt.wait_idle()
    finally:
        page._normalize.set(True)
        page.timing.start.set(0.0)
        page.timing.fade_in.set("0")
        page.timing.fade_out.set("0")
    assert not qt.messages("error")
    intro = levels(out, 0.5, pre="bandpass=f=1000:w=50,bandpass=f=1000:w=50")
    song = levels(out, 0.5, pre="bandpass=f=220:w=30,bandpass=f=220:w=30")
    assert max(intro) < -60
    middle = song[5]
    assert song[0] < middle - 10 and song[-1] < middle - 10
