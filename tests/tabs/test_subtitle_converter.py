"""Subtitle Converter: files and a video's track, into each format, re-timed."""

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]


@pytest.fixture(scope="module")
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


def _convert(ui, tab, fmt, out):
    tab.fmt_var.set(fmt)
    tab._fmt_changed()
    tab.out_row.var.set(out)
    tab._convert()
    ui.wait_idle(60)
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    with open(out, encoding="utf-8") as fh:
        return fh.read()


def test_file_into_every_format(ui, media, outdir):
    ui.reset()
    tab = ui.open("Subtitle Converter")
    tab.load_file(media["srt"])
    ui.pump(0.3)
    assert not tab.tracks and tab.out_row.var.get().endswith(".srt")
    tab.shift_var.set("1.5")
    vtt = _convert(ui, tab, "vtt", str(outdir / "subs.vtt"))
    assert vtt.startswith("WEBVTT") and "00:00:02.000 --> 00:00:03.500" in vtt and "ünïcödé" in vtt
    tab.shift_var.set("0")
    lrc = _convert(ui, tab, "lrc", str(outdir / "subs.lrc"))
    assert lrc.startswith("[00:00.50]Hello world")
    ass = _convert(ui, tab, "ass", str(outdir / "subs.ass"))
    assert "Dialogue: 0,0:00:00.50,0:00:02.00" in ass
    tab.load_file(str(outdir / "subs.lrc"))  # and lyrics back to subtitles
    ui.pump(0.3)
    srt = _convert(ui, tab, "srt", str(outdir / "back.srt"))
    assert "00:00:00,500 --> 00:00:02,500\nHello world" in srt  # lyrics: up until the next line


def test_a_video_track(ui, media, outdir, tmp_path):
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
    ui.reset()
    tab = ui.open("Subtitle Converter")
    tab.load_file(video)
    ui.pump(0.5)
    assert len(tab.tracks) == 1 and "eng" in tab.tracks[0][0]
    from tabs.social.subtitle_converter import RATE_FIXES

    tab.rate_var.set(RATE_FIXES["25_to_24"])
    out = _convert(ui, tab, "srt", str(outdir / "from video.srt"))
    assert "00:00:00,521 --> 00:00:02,083" in out  # 0.5 and 2.0 s × 25/24
