"""Audio Replacer on the Qt window: the soundtrack replaced, mixed, removed."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("replacer")
    texts = qt.texts("replacer")
    assert "Audio Replacer" in texts
    assert "Loop the new audio if it's shorter than the video" in texts
    assert "APPLY" in texts  # the emoji Tk put before it is gone


def test_nothing_chosen_says_so(qt):
    page = qt.open("replacer")
    page.src_row.set("")
    page.render()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_the_soundtrack_is_replaced(qt, media, tmp_path):
    page = qt.open("replacer")
    out = tmp_path / "new.mp4"
    page.src_row.set(media["h264"])
    page.audio_row.set(media["mp3"])
    page.out_row.set(str(out))
    page.mode_var.set(page.modeChoices[0])
    page.render()
    assert page.job.busy
    qt.wait_idle()
    info = ff.probe(str(out), use_cache=False)
    assert info.has_video and info.has_audio
    assert info.duration == pytest.approx(ff.probe(media["h264"]).duration, abs=0.2)
    assert not page.job.busy


@pytest.mark.ffmpeg
def test_all_sound_removed(qt, media, tmp_path):
    page = qt.open("replacer")
    out = tmp_path / "quiet.mp4"
    page.src_row.set(media["h264"])
    page.out_row.set(str(out))
    page.mode_var.set(page.modeChoices[3])
    page.render()
    qt.wait_idle()
    info = ff.probe(str(out), use_cache=False)
    assert info.has_video and not info.has_audio
