"""Clip Looper on the Qt window: the section on the timeline, repeats to a length."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("clip_looper")
    texts = qt.texts("clip_looper")
    assert "Clip Looper" in texts
    assert "Stutter" in texts
    assert "Keep the rest of the clip before and after the loop" in texts


@pytest.mark.ffmpeg
def test_the_section_and_the_timeline_go_together(qt, media):
    page = qt.open("clip_looper")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    page.section.set(1, 3)
    assert page.timeline.get_range() == pytest.approx((1.0, 3.0))
    page.timeline.drag("end", 4.0)
    assert ff.parse_time(page.section.end.var.get()) == pytest.approx(4.0)
    page.timeline.seek(0.5)
    page.mark_in()
    assert ff.parse_time(page.section.start.var.get()) == pytest.approx(0.5)


@pytest.mark.ffmpeg
def test_a_section_without_an_end_is_explained(qt, media):
    page = qt.open("clip_looper")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    page.section.end.var.set("")
    page.render()
    assert qt.messages("warning")
    page.section.set(0, 2)


@pytest.mark.ffmpeg
def test_repeats_until_a_length(qt, media, tmp_path):
    page = qt.open("clip_looper")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    page.mode_var.set("simple")
    page.section.set(1, 2)
    page.fill_var.set("3.5")
    page.context_var.set(False)
    out = str(tmp_path / "filled.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.fill_var.set("")
    page.context_var.set(True)
    assert not qt.messages("error"), qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.require_video().duration == pytest.approx(3.5, abs=0.1)
    assert info.require_audio().duration == pytest.approx(3.5, abs=0.1)
