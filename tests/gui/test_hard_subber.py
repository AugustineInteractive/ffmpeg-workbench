"""Hard-Subber on the Qt window: subtitles burned in (odd names and old encodings
too), shifted in time, previewed; dropped files go in the right box."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core.tools import ToolId

pytestmark = [pytest.mark.qt]


def _no_errors(qt):
    assert not qt.messages("error"), qt.messages("error")
    assert not qt.messages("warning"), qt.messages("warning")


def test_the_page_shows_its_settings(qt):
    qt.open("hard_subber")
    texts = qt.texts("hard_subber")
    assert "External subtitle file" in texts
    assert "Apply this style to .ass subtitles too (replaces their styling)" in texts
    assert "BURN SUBTITLES" in texts


def test_no_subtitles_chosen_says_so(qt, media):
    page = qt.open("hard_subber")
    page.load_file(media["h264"])
    page.sub_row.set("")
    page.track_var.set(page.trackChoices[0])
    page.render()
    assert any("Choose a subtitle file" in m for m in qt.messages("warning"))


def test_subtitles_dropped_on_the_page_go_in_their_box(qt, tmp_path):
    from gui.kit.drop_route import route

    page = qt.shell.page(ToolId.HARD_SUBBER.value)
    srt = tmp_path / "talk.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n")
    assert route(page, str(srt))
    assert page.sub_row.path == str(srt)
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"x")
    assert not route(page, str(clip))  # a video is the page's own file
    page.sub_row.set("")


@pytest.mark.ffmpeg
def test_the_preview_shows_the_subtitles(qt, media):
    page = qt.open("hard_subber")
    page.load_file(media["h264"])
    page.sub_row.set(media["srt"])
    page.sub_row.flush()
    qt.wait_for(lambda: "subtitles" in page.preview._vf, 10)
    qt.wait_for(lambda: page.preview.current_image() is not None, 30)


@pytest.mark.ffmpeg
def test_legacy_encoding_and_odd_name(qt, media, outdir, tmp_path):
    page = qt.open("hard_subber")
    page.load_file(media["h264"])
    odd = tmp_path / "it's, [odd]; name.srt"
    odd.write_bytes(
        "1\n00:00:00,500 --> 00:00:03,000\nCafé crème — 50% {x}\n".encode("cp1252", "replace")
    )
    page.sub_row.set(str(odd))
    page.sub_row.flush()
    page.box_var.set(True)
    out = str(outdir / "subbed.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle(240)
    _no_errors(qt)
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.has_audio and info.duration >= 3.5
    page.box_var.set(False)


def _brightest(path, at):
    cmd = [ff.ffmpeg_path(), "-v", "error", "-ss", str(at), "-i", path, "-frames:v", "1"]
    cmd += ["-vf", "format=gray", "-f", "rawvideo", "-"]
    return max(subprocess.run(cmd, capture_output=True, check=True, timeout=60).stdout)


@pytest.mark.ffmpeg
def test_shifted(qt, outdir, tmp_path):
    dark = str(tmp_path / "dark.mp4")
    ff.check(
        [
            *[ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "color=c=black:s=640x360:d=6"],
            *["-pix_fmt", "yuv420p", dark],
        ]
    )
    subs = tmp_path / "s.srt"
    subs.write_text("1\n00:00:00,500 --> 00:00:03,000\nHello there\n", encoding="utf-8")
    page = qt.open("hard_subber")
    page.load_file(dark)
    page.sub_row.set(str(subs))
    page.sub_row.flush()
    page.shift_var.set("2")  # now 2.5 - 5.0
    out = str(outdir / "shifted.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle(240)
    _no_errors(qt)
    page.shift_var.set("abc")
    page.out_row.set(str(outdir / "never.mp4"))
    page.render()
    refused = bool(qt.messages("warning"))
    page.shift_var.set("0")
    assert refused and not (outdir / "never.mp4").exists()
    assert ff.probe(out, use_cache=False).duration == pytest.approx(6, abs=0.1)
    assert _brightest(out, 1.0) < 40  # not yet
    assert _brightest(out, 3.5) > 200  # later than in the file
