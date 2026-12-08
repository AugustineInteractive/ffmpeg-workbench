"""Batch Joiner on the Qt window: clips joined losslessly, or re-encoded to match,
sorted, with a chapter per clip; an input is never overwritten."""

from __future__ import annotations

import os
import shutil

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("batch_joiner")
    texts = qt.texts("batch_joiner")
    assert "Batch Joiner" in texts
    assert "Add Files" in texts
    assert "JOIN ALL CLIPS" in texts


def test_one_file_is_not_enough(qt, media):
    page = qt.open("batch_joiner")
    page.act("clear")
    page.add_paths([media["h264"]])
    page.render()
    assert qt.messages("warning")
    page.act("clear")


@pytest.mark.ffmpeg
def test_the_list_is_put_in_order(qt, media):
    page = qt.open("batch_joiner")
    page.act("clear")
    qt.choose_file([media["nasty"], media["h264"]])
    page.act("add")
    assert len(page.files) == 2
    page.choose(1)
    page.act("up")
    assert page.file_paths[0] == media["h264"] and page.chosen == 0
    page.act("down")
    assert page.file_paths[1] == media["h264"]
    page.act("name")
    assert page.file_paths == sorted(page.file_paths, key=lambda p: os.path.basename(p).lower())
    page.choose(0)
    page.act("remove")
    assert len(page.files) == 1
    page.act("clear")


@pytest.mark.ffmpeg
def test_mismatched_files_are_re_encoded_when_agreed(qt, media, tmp_path):
    page = qt.open("batch_joiner")
    page.act("clear")
    page.add_paths([media["h264"], media["h264_1080p25"]])
    out = str(tmp_path / "joined.mp4")
    page.out_var.set(out)
    page.reencode_var.set(False)
    qt.answer(0)  # yes, re-encode
    page.render()
    qt.wait_idle()
    assert any(kind == "question" for kind, _t, _x in qt.asked) or page.reencode_var.get()
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.has_audio
    assert 10.8 <= info.duration <= 11.2
    page.reencode_var.set(False)
    page.act("clear")


@pytest.mark.ffmpeg
def test_lossless_with_hostile_names_and_chapters(qt, media, tmp_path):
    page = qt.open("batch_joiner")
    page.act("clear")
    page.add_paths([media["nasty"], media["h264"]])
    page.chapters_var.set(True)
    out = str(tmp_path / "chaptered.mp4")
    page.out_var.set(out)
    page.render()
    qt.wait_idle()
    page.chapters_var.set(False)
    assert not qt.messages("error"), qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert 11.8 <= info.duration <= 12.2
    names = [(c.get("tags") or {}).get("title") for c in info.chapters]
    assert names == [os.path.splitext(os.path.basename(p))[0] for p in page.file_paths]
    page.act("clear")


@pytest.mark.ffmpeg
def test_an_input_is_never_overwritten(qt, media, tmp_path):
    src = tmp_path / "a.mp4"
    shutil.copy(media["h264"], src)
    page = qt.open("batch_joiner")
    page.act("clear")
    page.add_paths([str(src), media["h264_b"]])
    page.out_var.set(str(src))
    page.render()
    qt.wait_idle()
    assert any("same as an input" in m for m in qt.messages())
    assert os.path.getsize(src) == os.path.getsize(media["h264"])
    page.act("clear")
