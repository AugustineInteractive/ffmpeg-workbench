"""Thumbnail Maker on the Qt window: a frame as a picture, suggestions, batches."""

from __future__ import annotations

import os

import pytest

from core import ffmpeg as ff
from core.ops import thumbnail as th

pytestmark = [pytest.mark.qt]


def _open(qt, src=None):
    page = qt.open("thumbnail")
    if src:
        page.load_file(src)
    return page


def _pixel(path: str, x: int, y: int) -> tuple[int, int, int]:
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-i", path]
    vf = f"crop=1:1:{x}:{y},format=rgb24"
    r = ff.capture([*cmd, "-vf", vf, "-frames:v", "1", "-f", "rawvideo", "-"], text=False)
    assert r.returncode == 0 and len(r.stdout) == 3
    return r.stdout[0], r.stdout[1], r.stdout[2]


def test_the_page_shows_its_settings(qt):
    _open(qt)
    texts = qt.texts("thumbnail")
    assert "Thumbnail Maker" in texts
    assert "Black stroke/outline" in texts
    assert "YouTube HD (1920×1080)" in texts


def test_nothing_chosen_says_so(qt):
    page = _open(qt)
    page._src_var.set("")
    page.render()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
@pytest.mark.parametrize("fit", [th.Fit.FILL, th.Fit.BLUR])
def test_a_vertical_thumbnail_without_black_bars(qt, media, tmp_path, fit):
    page = _open(qt, media["h264"])
    page._size.var.set("vertical")
    page._size.fit.value = fit
    qt.wait_for(lambda: page._preview_job is None and page._frame.preview._vf != "", 10)
    page._frame.var.set(2.0)
    page._fmt_var.set("png")
    out = tmp_path / f"vertical_{fit.value}.png"
    page._out_var.set(str(out))
    page.render()
    qt.wait_idle()
    page._size.var.set("yt_hd")
    page._size.fit.value = th.Fit.BARS
    assert not qt.messages("error") and not qt.messages("warning")
    pic = ff.probe(str(out), use_cache=False).require_video()
    assert (pic.width, pic.height) == (1080, 1920)
    assert max(_pixel(str(out), 540, 100)) > 40


@pytest.mark.ffmpeg
@pytest.mark.parametrize("fmt", ["png", "webp"])
def test_the_end_and_a_caption(qt, media, tmp_path, fmt):
    page = _open(qt, media["h264"])
    page._frame.var.set(9999)  # past the end: clamped to the last frame
    page._caption.use.set(True)
    page._caption.text.set("It's 50% OFF: now")
    page._fmt_var.set(fmt)
    out = tmp_path / "thumb.jpg"  # wrong extension: the format wins
    page._out_var.set(str(out))
    page.render()
    qt.wait_idle()
    page._caption.use.set(False)
    page._fmt_var.set("png")
    page._frame.var.set(0)
    assert not qt.messages("error")
    assert os.path.getsize(os.path.splitext(out)[0] + "." + fmt) > 1000


@pytest.mark.ffmpeg
def test_suggests_frames_across_the_video(qt, media):
    page = _open(qt, media["h264"])
    page.suggest_frames()
    qt.wait_for(lambda: bool(page.suggestions), 60)
    times = page.suggestions
    assert 3 <= len(times) <= 6 and times == sorted(times)
    assert times[-1] - times[0] > 2
    assert len(page._frame.found) == len(times)  # a button for each
    page.go_to(times[2])
    assert page._frame.var.get() == pytest.approx(times[2])


@pytest.mark.ffmpeg
def test_a_batch_into_a_folder(qt, media, tmp_path):
    page = _open(qt, media["h264"])
    page._batch.on.set(True)
    page._batch.interval.set("2")
    qt.choose_file(str(tmp_path))
    page.render()
    qt.wait_idle()
    page._batch.on.set(False)
    folder = tmp_path / "h264_720p30_aac thumbnails"
    assert len(os.listdir(folder)) >= 3


def test_a_bad_interval_is_explained(qt, media):
    page = _open(qt, media["h264"])
    page._batch.on.set(True)
    page._batch.interval.set("99999")
    page.render()
    page._batch.on.set(False)
    page._batch.interval.set("10")
    assert "The interval must be a number of seconds shorter than the video." in qt.messages(
        "warning"
    )
