"""Dropped files go to the box made for them; file:// addresses become paths."""

from __future__ import annotations

import pytest

from core import drop_route as dr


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
