"""Codec Cruncher on the Qt window: a video re-encoded with any codec."""

from __future__ import annotations

import os
import re

import pytest

from core import ffmpeg as ff
from core.ops import codec as co

pytestmark = [pytest.mark.qt]


def _crunch(qt, src, out, *, codec, container="auto", audio="aac256", copy_video=False):
    page = qt.open("codec")
    page.src_row.set(src)
    page.src_row.flush()
    page.copy_video.set(copy_video)
    page.encoder.set_codec(codec)
    page.encoder._hw_var.set(page.encoder._hw_choices[1][1])  # software: the same anywhere
    page.container_var.set(container)
    page.audio_var.set(co.AUDIO[audio].label)
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.copy_video.set(False)
    page.container_var.set("auto")
    page.out_row.set("")
    assert not qt.messages("error"), qt.messages("error")
    return ff.probe(out, use_cache=False)


def test_the_page_shows_its_settings(qt):
    qt.open("codec")
    texts = qt.texts("codec")
    assert "Codec Cruncher" in texts
    assert "ENCODE VIDEO" in texts
    assert "Test 10 seconds first - how big, how long?" in texts


def test_nothing_chosen_says_so(qt):
    page = qt.open("codec")
    page.src_row.set("")
    page.render()
    page.sample()
    assert len(qt.messages("warning")) == 2


@pytest.mark.ffmpeg
def test_reencoded_to_hevc_and_opus(qt, media, outdir):
    info = _crunch(
        qt, media["h264"], str(outdir / "c.mkv"), codec="hevc", container="mkv", audio="opus"
    )
    assert (info.require_video().codec, info.require_audio().codec) == ("hevc", "opus")
    assert info.duration == pytest.approx(6.0, abs=0.1)


@pytest.mark.ffmpeg
def test_the_video_copied(qt, media, outdir):
    info = _crunch(
        qt, media["vp9"], str(outdir / "v.mkv"), codec="h264", container="mkv",
        audio="copy", copy_video=True,
    )  # fmt: skip
    assert (info.require_video().codec, info.require_audio().codec) == ("vp9", "opus")


@pytest.mark.ffmpeg
def test_the_test_encode_predicts_the_size(qt, media, outdir):
    page = qt.open("codec")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    page.encoder.set_codec("h264")
    page.encoder._hw_var.set(page.encoder._hw_choices[1][1])
    page.audio_var.set(co.AUDIO["aac192"].label)
    out = outdir / "full.mp4"
    page.out_row.set(str(out))
    page.sample()
    qt.wait_idle()
    assert not qt.messages("info") and not qt.messages("error")  # the answer is on the page
    text = page.sampleText
    assert "whole video will be about" in text and "original" in text, text
    assert os.listdir(outdir) == []  # the test piece leaves nothing behind
    sizes = re.search(r"about ([\d.]+) (KB|MB)", text)
    assert sizes
    guess = float(sizes.group(1)) * (1024 if sizes.group(2) == "KB" else 1024 * 1024)
    page.render()
    qt.wait_idle()
    page.out_row.set("")
    assert guess == pytest.approx(os.path.getsize(out), rel=0.1)
