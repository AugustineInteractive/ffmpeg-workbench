"""Deshaker on the Qt window: two passes, the comparison, a second try."""

from __future__ import annotations

import shutil

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("deshaker")
    texts = qt.texts("deshaker")
    assert "Tripod mode (lock the frame completely - for shots meant to be static)" in texts
    assert "Auto zoom to hide borders (recommended)" in qt.shell.page("deshaker").zoomChoices


def test_a_bad_zoom_is_explained(qt, media):
    page = qt.open("deshaker")
    page.src_row.set(media["h264"])
    page.zoom_var.set("lots")
    page.render()
    assert any("Extra zoom" in m for m in qt.messages("warning"))
    page.zoom_var.set("0")


@pytest.mark.ffmpeg
def test_deshaker_two_pass_with_comparison(qt, media, tmp_path):
    page = qt.open("deshaker")
    page.src_row.set(media["nasty"])
    page.compare_var.set(True)
    out = str(tmp_path / "stable.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.has_audio and info.duration > 3.5
    assert info.require_video().width == 2560  # original | stabilised
    page.compare_var.set(False)


@pytest.mark.ffmpeg
def test_deshaker_second_try_skips_the_analysis(qt, media, tmp_path):
    src = str(tmp_path / "shaky.mp4")
    shutil.copyfile(media["h264"], src)  # a file of its own: nothing analysed yet
    page = qt.open("deshaker")
    page.src_row.set(src)
    page.log.clear()
    page.out_row.set(str(tmp_path / "steady_1.mp4"))
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    assert "vidstabdetect" in page.log.text and "Re-using" not in page.log.text
    page.log.clear()
    page.smooth_var.set(40)  # only pass 2 changes
    second = str(tmp_path / "steady_2.mp4")
    page.out_row.set(second)
    page.render()
    qt.wait_idle()
    assert "re-using" in page.status.lower()
    assert "Re-using" in page.log.text and "vidstabdetect" not in page.log.text
    assert ff.probe(second, use_cache=False).duration > 3.5
    page.smooth_var.set(15)
