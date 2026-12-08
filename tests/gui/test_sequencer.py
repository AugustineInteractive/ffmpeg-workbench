"""Multi-Clip Sequencer on the Qt window: clips trimmed on the timeline, joined
through black."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from tests.gui.cutting_helpers import mean_rgb

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("sequencer")
    texts = qt.texts("sequencer")
    assert "Multi-Clip Sequencer" in texts
    assert "A chapter for each clip" in texts
    assert "JOIN" in texts


def test_no_clips_says_so(qt):
    page = qt.open("sequencer")
    page.act("clear")
    page.render()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_a_clip_is_trimmed_on_the_timeline(qt, media):
    page = qt.open("sequencer")
    page.act("clear")
    assert page.add_paths([media["h264"], media["h264_b"]]) == 2
    page.choose(0)
    page.timeline.drag("start", 1.0)
    page.timeline.drag("end", 3.0)
    assert ff.parse_time(page.trim.start.var.get()) == pytest.approx(1.0)
    page.act("apply")
    assert page.clips[0].start == pytest.approx(1.0) and page.clips[0].end == pytest.approx(3.0)
    page.trim.set(4, 2)
    page.act("apply")
    assert qt.messages("warning")
    page.choose(1)
    page.act("up")
    assert page.chosen == 0 and page.clips[0].path == media["h264_b"]
    page.act("clear")


@pytest.mark.ffmpeg
def test_fades_through_black(qt, media, tmp_path):
    page = qt.open("sequencer")
    page.act("clear")
    assert page.add_paths([media["h264"], media["h264_b"]]) == 2
    for row in (0, 1):
        page.choose(row)
        page.trim.set(0, 2)
        page.act("apply")
    page.lossless_var.set(False)
    page.dip_var.set(True)
    out = str(tmp_path / "dipped.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.dip_var.set(False)
    page.act("clear")
    assert not qt.messages("error"), qt.messages("error")
    assert ff.probe(out, use_cache=False).duration == pytest.approx(4.0, abs=0.1)
    assert max(mean_rgb(out, 1.98)) < 40  # black at the join
    assert max(mean_rgb(out, 1.0)) > 60  # the picture between joins
