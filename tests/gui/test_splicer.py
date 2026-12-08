"""The Splicer on the Qt window: parts of mixed clips stitched together; the
chosen part follows the timeline."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _empty(page):
    while page.segments:
        page.act("last")


def test_the_page_shows_its_settings(qt):
    qt.open("splicer")
    texts = qt.texts("splicer")
    assert "The Splicer" in texts
    assert "SPLICE & EXPORT" in texts


def test_nothing_to_splice_says_so(qt):
    page = qt.open("splicer")
    _empty(page)
    page.render()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_the_chosen_segment_follows_the_timeline(qt, media):
    page = qt.open("splicer")
    _empty(page)
    qt.choose_file(media["h264"])
    page.act("add")
    assert page.chosen == 0 and page.timeline.length == pytest.approx(6.0, abs=0.1)
    page.timeline.drag("start", 1.0)
    page.timeline.drag("end", 2.5)
    seg = page.segments[0]
    assert (seg.start.get(), seg.end.get()) == ("1.000", "2.500")
    assert "1 segments" in page.totalText or "1.5" in seg.lengthText
    page.act("again")  # the next part of the same clip
    assert len(page.segments) == 2 and page.chosen == 1
    assert float(page.segments[1].start.get()) == pytest.approx(2.5)
    page.act("up")
    assert page.chosen == 0
    page.segments[0].end.set("abc")
    assert "invalid" in page.segments[0].lengthText
    page.render()
    assert "Segment 1" in qt.messages("warning")[-1]
    _empty(page)


@pytest.mark.ffmpeg
def test_segments_from_mixed_sources(qt, media, tmp_path):
    page = qt.open("splicer")
    _empty(page)
    for path, start, end in (
        (media["h264"], "00:01", "00:03"),
        (media["vertical_noaudio"], "0", "2"),
    ):
        qt.choose_file(path)
        page.act("add")
        page.segments[-1].start.set(start)
        page.segments[-1].end.set(end)
    out = str(tmp_path / "spliced.mp4")
    page.out_var.set(out)
    page.render()
    qt.wait_idle()
    _empty(page)
    assert not qt.messages("error"), qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.has_audio
    assert 3.9 <= info.duration <= 4.15
