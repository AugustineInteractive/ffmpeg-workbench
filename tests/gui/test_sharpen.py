"""Sharpen on the Qt window: before and after frames, the render."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt, pytest.mark.ffmpeg]


def test_a_chosen_video_shows_before_and_after(qt, media):
    page = qt.open("sharpen")
    page.load_file(media["h264"])
    before, after = page.compare.view_before, page.compare.view_after
    qt.wait_for(
        lambda: before.current_image() is not None and after.current_image() is not None, 30
    )
    assert page.out_row.path.endswith(".mp4")  # a name was suggested
    qt.wait_for(lambda: after._vf != "", 5)  # the filter reaches the "after" side
    assert "cas" in after._vf


def test_the_radius_is_for_unsharp_only(qt):
    page = qt.open("sharpen")
    page.method_var.set(page.methodChoices[1])
    assert page.unsharp()
    page.method_var.set(page.methodChoices[0])
    assert not page.unsharp()


def test_sharpened(qt, media, tmp_path):
    page = qt.open("sharpen")
    out = tmp_path / "sharp.mp4"
    page.src_row.set(media["h264"])
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    info = ff.probe(str(out), use_cache=False)
    assert info.has_video
    assert info.duration == pytest.approx(ff.probe(media["h264"]).duration, abs=0.2)
