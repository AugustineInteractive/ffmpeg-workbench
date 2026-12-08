"""Dropped files go to the box made for them; file:// addresses become paths."""

from __future__ import annotations

import os
import tkinter as tk

import pytest

from core import drop_route as dr
from core.tools import ToolId


def _accepts(path: str, kind: str) -> bool:
    ext = path.rsplit(".", 1)[-1]
    return {"subtitle": {"srt", "ass"}, "audio": {"mp3", "wav"}, "image": {"png"}}.get(
        kind, set()
    ).__contains__(ext)


BOXES = [dr.Box("src", "media"), dr.Box("subs", "subtitle"), dr.Box("music", "audio")]


def test_subtitles_go_to_the_subtitle_box():
    assert dr.choose("/a/b.srt", "subtitle", False, BOXES, _accepts, video_loaded=False) == "subs"


def test_a_video_goes_to_the_main_source():
    assert dr.choose("/a/b.mp4", "video", True, BOXES, _accepts, video_loaded=True) is None


def test_sound_goes_to_the_sound_box_only_once_a_video_is_loaded():
    assert dr.choose("/a/m.mp3", "audio", True, BOXES, _accepts, video_loaded=False) is None
    assert dr.choose("/a/m.mp3", "audio", True, BOXES, _accepts, video_loaded=True) == "music"


def test_nothing_fits_means_the_main_source():
    assert dr.choose("/a/x.png", "image", False, BOXES, _accepts, video_loaded=False) is None


def test_an_empty_box_is_preferred(tmp_path):
    full = tmp_path / "old.srt"
    full.write_text("1")
    boxes = [dr.Box("a", "subtitle", str(full)), dr.Box("b", "subtitle")]
    assert dr.choose("/n.srt", "subtitle", False, boxes, _accepts, video_loaded=False) == "b"


@pytest.mark.parametrize(
    ("uri", "windows", "path"),
    [
        ("file:///home/me/My%20Clip.mp4", False, "/home/me/My Clip.mp4"),
        ("file:///C:/Clips/a%23b.mp4", True, "C:/Clips/a#b.mp4"),
        ("file://localhost/tmp/x.srt", False, "/tmp/x.srt"),
        ("file://server/share/a.mp4", True, "//server/share/a.mp4"),
        ("file://D:/a/My%20Clip.mp4", True, "D:/a/My Clip.mp4"),
        ("/plain/path.mp4", False, "/plain/path.mp4"),
        ("file:///home/%C3%A9t%C3%A9.mp4", False, "/home/été.mp4"),
    ],
)
def test_from_uri(uri, windows, path):
    assert dr.from_uri(uri, windows=windows) == path


@pytest.mark.gui
def test_subtitles_dropped_on_the_hard_subber(ui, tmp_path):
    from tabs.kit.drop_route import route

    page = ui.open(ToolId.HARD_SUBBER)
    srt = tmp_path / "talk.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n")
    assert route(page, str(srt))
    assert page.sub_row.path == str(srt)


@pytest.mark.gui
def test_a_video_dropped_on_the_hard_subber_is_its_video(ui, tmp_path):
    from tabs.kit.drop_route import route

    page = ui.open(ToolId.HARD_SUBBER)
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"x")
    assert not route(page, str(clip))


@pytest.mark.gui
def test_sound_dropped_on_the_audio_replacer_with_a_video(ui, tmp_path):
    from tabs.kit import settings_capture as sc
    from tabs.kit.drop_route import route

    page = ui.open(ToolId.AUDIO_REPLACER)
    for var in sc.variables(page).values():  # (earlier tests may have left files in its boxes)
        if isinstance(var, tk.StringVar) and os.path.isfile(var.get().strip()):
            var.set("")
    page.src_row.set("")
    page.audio_row.set("")
    page.out_row.set("")
    clip, song = tmp_path / "clip.mp4", tmp_path / "song.mp3"
    clip.write_bytes(b"x")
    song.write_bytes(b"x")
    assert not route(page, str(song))  # no video yet: it's the page's main file
    page.src_row.set(str(clip))
    assert route(page, str(song))
    assert page.audio_row.path == str(song)


@pytest.mark.gui
def test_music_dropped_on_the_music_ducker(ui, tmp_path):
    page = ui.open(ToolId.MUSIC_DUCKER)
    clip, song = tmp_path / "talk.mp4", tmp_path / "song.mp3"
    clip.write_bytes(b"x")
    song.write_bytes(b"x")
    assert page.load_file(str(clip))
    assert page.load_file(str(song))
    assert page._src_var.get() == str(clip)
    assert page._music_var.get() == str(song)
