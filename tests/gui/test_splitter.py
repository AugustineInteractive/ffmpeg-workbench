"""Manual Multi-Splitter on the Qt window: the list filled in one go, clips named
and checked, each saved as its own file."""

from __future__ import annotations

import os
import shutil

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    page = qt.open("splitter")
    texts = qt.texts("splitter")
    assert "Manual Multi-Splitter" in texts
    assert "Add Split Range" in texts
    assert "BATCH EXTRACT CLIPS" in texts
    assert len(page.rows) >= 1


def test_nothing_loaded_says_so(qt):
    page = qt.open("splitter")
    page.file_path = ""
    page.render()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_the_list_fills_in_one_go(qt, media):
    page = qt.open("splitter")
    page.on_source_loaded(media["h264"])
    page.fill_bar.parts_var.set("12")
    page.fill("equal")
    assert len(page.split_rows) == 12  # past the old limit of 10
    page.fill_bar.every_var.set("2")
    page.fill("every")
    assert len(page.split_rows) == 3  # a 6 s video
    assert page.split_rows[-1].end.get().startswith("00:00:06")
    assert len(page.bands) == 3
    page.fill_bar.fill_clipboard("0:00 Intro\n0:02 Middle\n0:04 End")
    assert page.split_rows[0].suffix.get().endswith("Intro")
    page.fill_bar.fill_clipboard("nothing here")
    assert "No times found" in qt.messages("warning")[-1]


@pytest.mark.ffmpeg
def test_a_clip_takes_the_timeline_range(qt, media):
    page = qt.open("splitter")
    page.on_source_loaded(media["h264"])
    page.timeline.drag("start", 1.0)
    page.timeline.drag("end", 2.5)
    page.fromTimeline(page.split_rows[0])
    assert page.split_rows[0].start.get() == "00:00:01.000"
    assert page.split_rows[0].end.get() == "00:00:02.500"


@pytest.mark.ffmpeg
def test_clips_are_saved_and_named(qt, media, tmp_path):
    src = tmp_path / "source clip.mp4"
    shutil.copy(media["h264"], src)
    page = qt.open("splitter")
    page.src_row.set(str(src))
    page.src_row.flush()
    for r in list(page.split_rows):
        page.removeRow(r)
    for a, b in (("0", "2"), ("00:02", "00:04.5")):
        page.addRow()
        page.split_rows[-1].start.set(a)
        page.split_rows[-1].end.set(b)
    page.copy_mode.set(False)
    page.render()
    qt.wait_idle()
    outs = sorted(p for p in os.listdir(tmp_path) if p != "source clip.mp4")
    assert outs == ["source clip_clip1.mp4", "source clip_clip2.mp4"], outs
    assert 2.4 <= ff.probe(str(tmp_path / outs[1]), use_cache=False).duration <= 2.6
    assert qt.asked[-1][0] == "info"
    # duplicate suffixes are refused up-front
    page.split_rows[1].suffix.set(page.split_rows[0].suffix.get())
    page.render()
    assert "different suffixes" in qt.messages("warning")[-1]
    # a bad time is named
    page.split_rows[1].suffix.set("_two")
    page.split_rows[0].start.set("abc")
    page.render()
    assert "Clip 1" in qt.messages("warning")[-1]
