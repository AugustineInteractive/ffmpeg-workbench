"""Subtitle Converter on the Qt window: files and a video's track, into each
format, re-timed."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _convert(qt, page, fmt, out):
    page.fmt_var.set(fmt)
    page.out_row.set(out)
    page.render()
    qt.wait_idle(60)
    assert not qt.messages("error"), qt.messages("error")
    with open(out, encoding="utf-8") as fh:
        return fh.read()


def test_the_page_shows_its_settings(qt):
    qt.open("subtitle_converter")
    texts = qt.texts("subtitle_converter")
    assert "LRC (song lyrics)" in texts
    assert "Leave out the text for the hard of hearing" in texts


def test_nothing_chosen_and_a_bad_shift_say_so(qt, media):
    page = qt.open("subtitle_converter")
    page.src_row.set("")
    page.render()
    assert qt.messages("warning")
    qt.reset()
    page.load_file(media["srt"])
    page.shift_var.set("soon")
    page.render()
    assert any("must be a number" in m for m in qt.messages("warning"))
    page.shift_var.set("0")


@pytest.mark.ffmpeg
def test_file_into_every_format(qt, media, outdir):
    page = qt.open("subtitle_converter")
    page.load_file(media["srt"])
    assert not page.tracks and page.out_row.path.endswith(".srt")
    page.fmt_var.set("vtt")
    assert page.out_row.path.endswith(".vtt")  # the name follows the format
    page.shift_var.set("1.5")
    vtt = _convert(qt, page, "vtt", str(outdir / "subs.vtt"))
    assert vtt.startswith("WEBVTT") and "00:00:02.000 --> 00:00:03.500" in vtt and "ünïcödé" in vtt
    page.shift_var.set("0")
    lrc = _convert(qt, page, "lrc", str(outdir / "subs.lrc"))
    assert lrc.startswith("[00:00.50]Hello world")
    ass = _convert(qt, page, "ass", str(outdir / "subs.ass"))
    assert "Dialogue: 0,0:00:00.50,0:00:02.00" in ass
    page.load_file(str(outdir / "subs.lrc"))  # and lyrics back to subtitles
    srt = _convert(qt, page, "srt", str(outdir / "back.srt"))
    assert "00:00:00,500 --> 00:00:02,500\nHello world" in srt  # lyrics: up until the next line


@pytest.mark.ffmpeg
def test_a_video_track(qt, media, outdir, tmp_path):
    video = str(tmp_path / "with subs.mkv")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-i",
            media["h264"],
            "-i",
            media["srt"],
            "-map",
            "0:v",
            "-map",
            "1",
            "-c:v",
            "copy",
            "-c:s",
            "srt",
            "-metadata:s:s:0",
            "language=eng",
            video,
        ]
    )
    page = qt.open("subtitle_converter")
    page.load_file(video)
    assert len(page.tracks) == 1 and "eng" in page.tracks[0][0]
    assert page.trackChoices == [page.tracks[0][0]]
    from gui.pages.social.subtitle_converter import RATE_FIXES

    page.rate_var.set(RATE_FIXES["25_to_24"])
    out = _convert(qt, page, "srt", str(outdir / "from video.srt"))
    assert "00:00:00,521 --> 00:00:02,083" in out  # 0.5 and 2.0 s × 25/24
    page.rate_var.set(RATE_FIXES["none"])
