"""Video Reverser on the Qt window: a boomerang whose backwards half plays faster."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("reverser")
    texts = qt.texts("reverser")
    assert "Video Reverser" in texts
    assert "Boomerang" in texts
    assert "Ping-pong loop" in texts


@pytest.mark.ffmpeg
def test_a_section_outside_the_clip_is_explained(qt, media):
    page = qt.open("reverser")
    page.src_row.set(media["h264"])
    page.mode_var.set("range")
    page.section.set(4, 2)
    page.render()
    assert qt.messages("warning")
    page.mode_var.set("full")


@pytest.mark.ffmpeg
def test_boomerang_plays_the_backwards_part_faster(qt, media, tmp_path):
    page = qt.open("reverser")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    page.mode_var.set("boomerang")
    page.section.set(0, 2)
    page.speed_var.set("2")
    out = str(tmp_path / "boomerang_fast.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.speed_var.set("1")
    page.mode_var.set("full")
    assert not qt.messages("error"), qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(3.0, abs=0.1)  # 2 s forwards + 2 s backwards at 2x
    assert info.require_audio().duration == pytest.approx(3.0, abs=0.1)
    assert info.require_video().duration == pytest.approx(3.0, abs=0.1)
