"""Universal Downsizer on the Qt window: a video made to fit a size limit."""

from __future__ import annotations

import os

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _custom(page, mb: str) -> None:
    from gui.pages.transcoder.downsizer import TARGETS

    page.target_var.set(list(TARGETS)[-1])
    page._target_mb.set(mb)


def test_the_page_shows_its_settings(qt):
    qt.open("downsizer")
    texts = qt.texts("downsizer")
    assert "Universal Downsizer" in texts
    assert "May lower the resolution" in texts
    assert "Best quality (two-pass, CPU)" in texts
    assert "RENDER DOWNSIZED VIDEO" in texts


def test_nothing_chosen_says_so(qt):
    page = qt.open("downsizer")
    page.src_row.set("")
    page.render()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_a_bad_size_is_explained(qt, media):
    page = qt.open("downsizer")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    _custom(page, "lots")
    page._show_plan()
    assert page.planWarn and "Size limit" in page.planText
    page.render()
    assert any("Size limit" in m for m in qt.messages("warning"))
    _custom(page, "10")


@pytest.mark.ffmpeg
def test_the_video_fits_the_limit(qt, media, outdir):
    page = qt.open("downsizer")
    page.src_row.set(media["h264_1080p25"])
    page.src_row.flush()
    assert "1920×1080" in page.about
    _custom(page, "0.5")
    out = str(outdir / "small.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error"), qt.messages("error")
    assert os.path.getsize(out) <= 500_000
    info = ff.probe(out, use_cache=False)
    assert info.has_video
    assert info.duration == pytest.approx(ff.duration_of(media["h264_1080p25"]), abs=0.2)
    _custom(page, "10")


@pytest.mark.ffmpeg
def test_split_into_parts(qt, media, outdir):
    page = qt.open("downsizer")
    page.src_row.set(media["h264_1080p25"])
    page.src_row.flush()
    _custom(page, "0.2")
    page._split.set(True)
    page._show_plan()
    assert "2" in page.planText.splitlines()[0]
    page.out_row.set(str(outdir / "small.mp4"))
    page.render()
    qt.wait_idle()
    page._split.set(False)
    _custom(page, "10")
    assert not qt.messages("error"), qt.messages("error")
    assert sorted(os.listdir(outdir)) == ["small_part1.mp4", "small_part2.mp4"]
    for name in ("small_part1.mp4", "small_part2.mp4"):
        assert os.path.getsize(outdir / name) <= 200_000
