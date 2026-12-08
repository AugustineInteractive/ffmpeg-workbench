"""Colour Match on the Qt window: both clips measured, the match rendered."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core.ops import color_match as cm

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("color_match")
    texts = qt.texts("color_match")
    assert "Match contrast too" in texts
    assert "Choose both files, then press Analyse." in texts


def test_a_missing_reference_says_so(qt, media):
    page = qt.open("color_match")
    page.src_row.set(media["h264"])
    page.ref_row.set("")
    page.analyse()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_colour_match_measures_and_renders(qt, media, tmp_path):
    page = qt.open("color_match")
    page.method.value = cm.Method.SPREAD
    page.src_row.set(media["h264"])
    page.ref_row.set(media["hevc10"])
    page.analyse()
    qt.wait_for(lambda: page._current_stats() is not None, 120)
    src_stats, ref_stats = page._current_stats()
    assert src_stats != ref_stats
    assert len(page.statRows) == 3
    assert page.current_filter().startswith("lutrgb=")
    out = str(tmp_path / "matched.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.duration > 3.5


@pytest.mark.ffmpeg
def test_colour_match_by_whole_histogram(qt, media, tmp_path):
    page = qt.open("color_match")
    page.src_row.set(media["h264"])
    page.ref_row.set(media["hevc10"])
    page.method.value = cm.Method.HISTOGRAM
    assert not page.spread()  # "match contrast too" means something for spread only
    page.analyse()
    qt.wait_for(lambda: page._current_stats() is not None, 120)
    assert page.current_filter().startswith("lut1d=")
    page.ch_vars["B"].set(False)
    page.strength_var.set(0.5)
    out = str(tmp_path / "matched_hist.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    assert ff.probe(out, use_cache=False).has_video
    page.method.value = cm.Method.SPREAD
    page.ch_vars["B"].set(True)
    page.strength_var.set(1.0)
