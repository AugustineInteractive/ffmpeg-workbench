"""Proxy Generator on the Qt window: light copies of camera files for editing."""

from __future__ import annotations

import os
import shutil

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("proxy")
    texts = qt.texts("proxy")
    assert "Proxy Generator" in texts
    assert "Burn in the clip name and timecode" in texts
    assert "GENERATE PROXIES" in texts


def test_no_files_says_so(qt):
    page = qt.open("proxy")
    page.files.clear()
    page.render()
    assert qt.messages("warning")


def test_no_suffix_is_explained(qt, media, tmp_path):
    page = qt.open("proxy")
    page.files.clear()
    page.load_file(media["h264"])
    page.place_var.set("suffix")
    page.suffix_var.set(" ")
    page.render()
    page.place_var.set("folder")
    page.suffix_var.set("_proxy")
    page.files.clear()
    assert any("suffix" in m for m in qt.messages("warning"))


def test_a_folder_adds_its_camera_files(qt, media, tmp_path):
    shutil.copyfile(media["h264"], tmp_path / "A.mp4")
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    page = qt.open("proxy")
    page.files.clear()
    qt.choose_file(str(tmp_path))
    page.files.addFolder()
    assert [os.path.basename(p) for p in page.file_paths] == ["A.mp4"]
    page.files.select(0, False, False)
    page.files.removeSelected()
    assert not page.file_paths


@pytest.mark.ffmpeg
def test_a_prores_proxy_is_made(qt, media, tmp_path):
    src = tmp_path / "A001_C002.mp4"
    shutil.copyfile(media["h264_1080p25"], src)
    page = qt.open("proxy")
    page.files.clear()
    page.load_file(str(src))
    page.render()
    qt.wait_idle()
    page.files.clear()
    assert not qt.messages("error"), qt.messages("error")
    info = ff.probe(str(tmp_path / "Proxy" / "A001_C002.mov"), use_cache=False)
    v = info.require_video()
    assert v.codec == "prores" and (v.width, v.height) == (960, 540)
    assert info.require_audio().codec == "pcm_s16le"
    page.skip_var.set(True)  # again: the clip has its proxy now
    page.load_file(str(src))
    page.render()
    page.skip_var.set(False)
    page.files.clear()
    assert any("nothing to do" in m for m in qt.messages("info"))
