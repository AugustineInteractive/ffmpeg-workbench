"""Auto-Subtitles on the Qt window: settings, refusals, and (with whisper.cpp's
sample and a model) speech to subtitles, a soft track, the hand-overs, and
animated word captions.

The speech tests need a speech sample and a model, which are too big for the
repo: set CROSSFADER_TEST_WHISPER_DIR to a folder holding ``ggml-base-q5_1.bin``
and ``jfk.wav`` (whisper.cpp's sample).  Skipped otherwise."""

from __future__ import annotations

import os
import re
import shutil

import pytest

from core import ffmpeg as ff
from core import whisper
from core.tools import ToolId

pytestmark = [pytest.mark.qt]

ASSETS = os.environ.get("CROSSFADER_TEST_WHISPER_DIR", "")
needs_assets = pytest.mark.skipif(
    not (
        ASSETS
        and os.path.isfile(os.path.join(ASSETS, "ggml-base-q5_1.bin"))
        and os.path.isfile(os.path.join(ASSETS, "jfk.wav"))
    ),
    reason="set CROSSFADER_TEST_WHISPER_DIR (ggml-base-q5_1.bin + jfk.wav)",
)


def _no_errors(qt):
    assert not qt.messages("error"), qt.messages("error")
    assert not qt.messages("warning"), qt.messages("warning")


def _install_base_model():
    shutil.copyfile(os.path.join(ASSETS, "ggml-base-q5_1.bin"), whisper.model_path("base"))
    with open(whisper.model_path("base") + ".ok", "w") as fh:
        fh.write("test\n")


def _jfk_video(outdir, name: str) -> str:
    video = str(outdir / name)
    picture = ["-f", "lavfi", "-i", "color=c=0x334455:s=640x360:d=11"]
    sound = ["-i", os.path.join(ASSETS, "jfk.wav"), "-shortest"]
    ff.check(
        [
            *[ff.ffmpeg_path(), "-y", *picture, *sound],
            *["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", video],
        ]
    )
    return video


def test_the_page_shows_its_settings(qt):
    page = qt.open("auto_subs")
    texts = qt.texts("auto_subs")
    assert "Translate the subtitles into English" in texts
    assert page.models.labels and page.models.model_key() == whisper.DEFAULT_MODEL


def test_the_caption_style_shows_for_word_captions_only(qt, media):
    from gui.pages.social.auto_subs.page import FORMATS

    page = qt.open("auto_subs")
    page.load_file(media["h264"])
    assert not page.wordsChosen and page.out_row.path.endswith(".srt")
    page.fmt_var.set(FORMATS["words"])
    assert page.wordsChosen and page.out_row.path.endswith("_captions.mp4")
    page.fmt_var.set(FORMATS["vtt"])
    assert page.out_row.path.endswith(".vtt")
    page.fmt_var.set(FORMATS["srt"])


@pytest.mark.ffmpeg
def test_a_file_without_sound_is_refused(qt, media):
    page = qt.open("auto_subs")
    page.load_file(media["vertical_noaudio"])
    assert page.trackChoices == ["(no audio)"]
    page.render()
    assert qt.messages("warning") or qt.messages("error")


@pytest.mark.ffmpeg
def test_a_part_after_the_end_is_refused(qt, media, outdir):
    if not whisper.cli_path():
        pytest.skip("no whisper-cli")
    page = qt.open("auto_subs")
    page.load_file(media["h264"])  # 6 s
    page.part.set(10, None)
    page.out_row.set(str(outdir / "never.srt"))
    page.render()
    page.part.start.var.set("")
    assert qt.messages("warning")
    assert not (outdir / "never.srt").exists()


@needs_assets
@pytest.mark.ffmpeg
def test_transcribe_mux_and_hand_over(qt, outdir):
    _install_base_model()
    video = _jfk_video(outdir, "jfk talk.mp4")
    page = qt.open("auto_subs")
    page.load_file(video)
    page.models.fill("base")
    page.render()
    qt.wait_idle(300)
    _no_errors(qt)
    srt = str(outdir / "jfk talk.srt")
    text = open(srt, encoding="utf-8").read()
    assert "-->" in text and "country" in text.lower()
    assert page.made
    page.mux()  # a soft subtitle track
    qt.wait_idle(120)
    _no_errors(qt)
    info = ff.probe(str(outdir / "jfk talk_subtitled.mp4"), use_cache=False)
    subs = [s for s in info.streams if s.type == "subtitle"]
    assert subs and subs[0].codec == "mov_text" and subs[0].language == "eng"
    page.burn()  # to the Hard-Subber
    hs = qt.shell.page(ToolId.HARD_SUBBER.value)
    assert hs.sub_row.path == srt and hs.src_row.path == video
    page.edit()  # ... or to the Subtitle Editor, beside the video
    ed = qt.shell.page(ToolId.SUBTITLE_EDITOR.value)
    assert ed.opened.path == srt and ed.video_row.path == video
    assert ed.history.doc.cues and not ed.history.unsaved


@needs_assets
@pytest.mark.ffmpeg
def test_only_part(qt, outdir):
    _install_base_model()
    page = qt.open("auto_subs")
    page.load_file(os.path.join(ASSETS, "jfk.wav"))
    page.models.fill("base")
    page.part.set(4, 8)
    out = str(outdir / "part.srt")
    page.out_row.set(out)
    page.render()
    qt.wait_idle(300)
    page.part.set(None, None)
    _no_errors(qt)
    text = open(out, encoding="utf-8").read()
    times = re.findall(r"(\d\d):(\d\d):(\d\d),(\d\d\d) -->", text)
    starts = [int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000 for h, m, s, ms in times]
    assert starts and min(starts) >= 3.9  # the whole file's times, from the part's start
    assert "fellow" not in text.lower()  # the words before 4 s are left out
    assert "country" in text.lower()


@needs_assets
@pytest.mark.ffmpeg
def test_animated_word_captions_are_burned_in(qt, outdir):
    from gui.pages.social.auto_subs.page import FORMATS
    from gui.pages.social.auto_subs.parts import WORD_STYLES

    _install_base_model()
    video = _jfk_video(outdir, "jfk words.mp4")
    page = qt.open("auto_subs")
    page.load_file(video)
    page.models.fill("base")
    page.fmt_var.set(FORMATS["words"])
    page.words.word_style_var.set(WORD_STYLES["pop"])
    page.render()
    qt.wait_idle(300)
    page.fmt_var.set(FORMATS["srt"])
    _no_errors(qt)
    out = str(outdir / "jfk words_captions.mp4")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.has_audio and info.duration > 10
    script = open(str(outdir / "jfk words_captions.ass"), encoding="utf-8").read()
    assert "COUNTRY" in script and "\\fscx118" in script  # popping, in capitals
