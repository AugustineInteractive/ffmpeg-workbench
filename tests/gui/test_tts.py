"""TTS Voice-Over on the Qt window."""

from __future__ import annotations

import re
import shutil

import pytest

from core import ffmpeg as ff
from core.ops import voiceover as vo
from tests.test_audio_b_146 import levels

pytestmark = [pytest.mark.qt]

offline_voice = pytest.mark.skipif(
    not (shutil.which("espeak-ng") or shutil.which("espeak")), reason="no offline voice"
)


def test_the_page_shows_its_boxes(qt):
    page = qt.open("tts")
    texts = qt.texts("tts")
    assert "TTS Voice-Over" in texts and "GENERATE & EXPORT" in texts
    assert not any(re.search(r"\btts\.[a-z]", text) for text in texts)  # every key found
    qt.wait_for(lambda: page.engine.choices or page.engine.missing, 30)


def test_a_style_preset_moves_the_sliders(qt):
    from gui.pages.audio.tts.shared import STYLE_PRESETS

    page = qt.open("tts")
    page.voice.preset.set(STYLE_PRESETS.label("Narrator (slow)"))
    try:
        assert page.sliders.rate.get() == -15 and page.sliders.pitch.get() == -4
    finally:
        page.voice.preset.set(STYLE_PRESETS.label("Normal"))
    assert page.sliders.rate.get() == 0


def test_the_counts_follow_the_script(qt):
    page = qt.open("tts")
    page.script.set_text("one two three")
    try:
        assert "3 words" in page.script.counts
    finally:
        page.script.clear()


def test_no_script_is_explained(qt):
    page = qt.open("tts")
    page.script.clear()
    page.render()
    assert qt.messages("warning")


def test_a_dropped_video_becomes_the_one_spoken_over(qt, media):
    page = qt.open("tts")
    try:
        assert page.load_file(media["h264"])
        assert page.output.on_video() and page.video.path.get() == media["h264"]
    finally:
        page.output.mode.set("standalone")
        page.output.out.set("")


@offline_voice
@pytest.mark.ffmpeg
def test_offline_speech_alone(qt, tmp_path):
    from gui.pages.audio.tts.shared import engine_system

    page = qt.open("tts")
    qt.wait_for(lambda: bool(page.engine.choices), 30)
    page.engine.var.set(engine_system())
    page.script.set_text("Testing the offline voice. One, two, three.")
    page.output.mode.set("standalone")
    page.output.fmt.value = vo.SpeechFormat.WAV
    out = str(tmp_path / "speech.wav")
    page.output.out.set(out)
    try:
        page.render()
        qt.wait_idle()
    finally:
        page.output.fmt.value = vo.SpeechFormat.MP3_320
        page.output.out.set("")
    assert not qt.messages("error") and not qt.messages("warning")
    info = ff.probe(out, use_cache=False)
    assert info.has_audio and info.duration > 1.5


@offline_voice
@pytest.mark.ffmpeg
def test_the_video_ducks_under_the_voice(qt, media, tmp_path):
    from gui.pages.audio.tts.shared import engine_system

    page = qt.open("tts")
    qt.wait_for(lambda: bool(page.engine.choices), 30)
    page.engine.var.set(engine_system())
    page.script.set_text("Testing the voice over.")
    page.load_file(media["h264"])
    page.video.mix_mode.set("duck")
    page.video.orig_vol.set(0.0)
    out = str(tmp_path / "tts_duck.mp4")
    page.output.out.set(out)
    try:
        page.render()
        qt.wait_idle()
    finally:
        page.video.mix_mode.set("mix")
        page.video.orig_vol.set(0.5)
        page.output.mode.set("standalone")
        page.output.out.set("")
    assert not qt.messages("error") and not qt.messages("warning")
    assert ff.probe(out, use_cache=False).duration == pytest.approx(6.0, abs=0.15)
    tone = levels(out, 0.5, pre="bandpass=f=440:w=40,bandpass=f=440:w=40")
    assert min(tone[1:3]) < tone[-1] - 15
