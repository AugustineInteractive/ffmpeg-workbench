"""Voice Changer on the Qt window."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from tests.test_audio_b_146 import levels

pytestmark = [pytest.mark.qt]


def _load(qt, page, path):
    page.src_row.set(path)
    page.src_row.flush()
    qt.pump(0.1)


def test_the_page_shows_its_settings(qt):
    qt.open("voice_changer")
    texts = qt.texts("voice_changer")
    assert "Voice Changer" in texts and "Surprise me" in texts


def test_surprise_me_picks_another_voice(qt):
    page = qt.open("voice_changer")
    before = page.preset_var.get()
    qt.click("voice_changer", "Surprise me")
    assert page.preset_var.get() != before and page.preset_var.get() in page.presetChoices
    page.preset_var.set(before)


def test_the_span_must_make_sense(qt, media):
    page = qt.open("voice_changer")
    _load(qt, page, media["mp3"])
    page.span_on.set(True)
    page.span.set(5.0, 3.0)
    try:
        page.render()
    finally:
        page.span_on.set(False)
    assert qt.messages("warning")
    assert not page.job.busy


@pytest.mark.ffmpeg
@pytest.mark.parametrize("ext", [".mp3", ".mp4"])
def test_the_voice_is_changed(qt, media, tmp_path, ext):
    page = qt.open("voice_changer")
    _load(qt, page, media["h264"])
    out = str(tmp_path / f"voice{ext}")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.has_audio and info.has_video == (ext == ".mp4")
    assert info.duration == pytest.approx(ff.duration_of(media["h264"]), abs=0.15)


@pytest.mark.ffmpeg
def test_only_between_two_times(qt, media, tmp_path):
    from gui.pages.audio.voice_changer import PRESET_LABELS

    page = qt.open("voice_changer")
    _load(qt, page, media["mp3"])
    page.preset_var.set(PRESET_LABELS["phone"])
    page.span_on.set(True)
    page.span.set(2.0, 4.0)
    out = str(tmp_path / "voice_span.wav")
    page.out_row.set(out)
    try:
        page.render()
        qt.wait_idle()
    finally:
        page.span_on.set(False)
        page.preset_var.set(PRESET_LABELS["chipmunk"])
    assert not qt.messages("error")
    lv = levels(out, 0.5)
    untouched = lv[0:4] + lv[9:16]
    assert max(untouched) - min(untouched) < 1.0
    assert all(v < lv[0] - 5 for v in lv[5:8])
