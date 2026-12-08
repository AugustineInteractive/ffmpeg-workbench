"""Media Generator on the Qt window: patterns, tones, a sync test."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from gui.pages.visuals import media_gen

pytestmark = [pytest.mark.qt]


def _reset(page) -> None:
    page.pattern_var.set(media_gen.PATTERNS["smpte_hd"])
    page.patternChosen()
    page.audio_var.set(media_gen.AUDIO["tone18"])
    page.timecode_var.set(False)
    page.dur_var.set("10")


def test_the_page_shows_its_settings(qt):
    page = qt.open("media_gen")
    texts = qt.texts("media_gen")
    assert "Burn in timecode and frame numbers" in texts
    assert "Game of Life" in page.patternChoices


def test_a_bad_length_is_explained(qt):
    page = qt.open("media_gen")
    page.dur_var.set("forever")
    page.render()
    assert qt.messages("warning")
    page.dur_var.set("10")


def test_nothing_to_make_is_explained(qt):
    page = qt.open("media_gen")
    page.pattern_var.set(media_gen.PATTERNS["none"])
    page.audio_var.set(media_gen.AUDIO["none"])
    page.render()
    assert qt.messages("warning") == ["Choose a pattern or an audio signal."]
    _reset(page)


@pytest.mark.ffmpeg
@pytest.mark.parametrize(
    "pattern,audio,ext",
    [("smpte_hd", "tone18", ".mp4"), ("countdown", "pop", ".mov"), ("none", "pink", ".wav")],
)
def test_media_generator(qt, tmp_path, pattern, audio, ext):
    page = qt.open("media_gen")
    page.pattern_var.set(media_gen.PATTERNS[pattern])
    page.patternChosen()
    page.audio_var.set(media_gen.AUDIO[audio])
    page.size_var.set("1280×720 (HD)")
    page.dur_var.set("4")
    out = str(tmp_path / f"gen_{pattern}{ext}")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error") and not qt.messages("warning")
    info = ff.probe(out, use_cache=False)
    assert info.has_video == (pattern != "none") and info.has_audio
    assert 3.9 <= info.duration <= 4.1
    assert info.audio is not None and info.audio.channels == 2
    _reset(page)


@pytest.mark.ffmpeg
def test_media_generator_sync_test_with_timecode(qt, tmp_path):
    page = qt.open("media_gen")
    page.pattern_var.set(media_gen.PATTERNS["sync"])
    page.patternChosen()
    assert page.audio() == "beeps"  # the sync pattern brings its beeps
    assert page.patternCode != "none"  # the timecode box shows
    page.timecode_var.set(True)
    page.size_var.set("1280×720 (HD)")
    page.dur_var.set("3")
    out = str(tmp_path / "sync.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.has_audio and 2.9 <= info.duration <= 3.1
    _reset(page)
