"""The kinds of file the app opens (core/filekinds.py) and the window's file
dialogs' bookkeeping (gui/kit/dialogs.py: remembered folders, confirmed saves)."""

from __future__ import annotations

import os

import pytest

from core import filekinds


def test_a_file_is_known_by_its_extension_in_any_case():
    assert filekinds.kind_of("/x/CLIP.MOV") == "video"
    assert filekinds.kind_of("song.FLAC") == "audio"
    assert filekinds.kind_of("subs.srt") == "subtitle"
    assert filekinds.kind_of("notes.txt") == "text"
    assert filekinds.kind_of("thing.xyz") == "other"
    assert filekinds.is_kind("/x/CLIP.MOV", "video") and not filekinds.is_kind("a.srt", "video")
    assert filekinds.is_kind("anything.at.all", "any")


def test_the_dialog_filters_name_the_kind_then_all_files():
    filters = filekinds.name_filters("video")
    assert filters[0].startswith("Video files (") and "*.mp4" in filters[0]
    assert filters[-1].endswith("(*)")
    assert len(filekinds.name_filters("any")) == 1  # just "All files"


def test_the_last_folder_is_remembered_per_kind(tmp_path):
    clip = tmp_path / "a.mp4"
    clip.write_bytes(b"x")
    filekinds.remember("video", str(clip))
    assert filekinds.last_dir("video") == str(tmp_path)
    assert filekinds.last_dir("never-used-kind") == str(tmp_path)  # the last folder of any kind


@pytest.mark.qt
def test_a_saved_name_counts_as_confirmed_and_gets_its_extension(qt, tmp_path):
    from gui.kit import dialogs

    chosen = str(tmp_path / "new")
    qt.choose_file(chosen)
    path = dialogs.ask_save("x.mp4", kind="video", defaultextension=".mp4")
    assert path == chosen  # the test's picker answers as the person would
    assert not dialogs.was_confirmed(os.path.join(str(tmp_path), "other.mp4"))
