"""Chapter Markers on the Qt window: chapters marked, edited, moved, read from the
video, checked, exported and written into a copy of the video."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core import filters as fl
from core import proc
from core.ops.shared import chapters_cmd

pytestmark = [pytest.mark.qt]


@pytest.fixture
def chaptered(tmp_path, media):
    meta = fl.write_ffmetadata(
        str(tmp_path / "meta.txt"), chapters=[(0, 2, "Opening"), (2, 4, ""), (4, 6, "Credits")]
    )
    out = str(tmp_path / "chaptered.mkv")
    assert proc.run(chapters_cmd(media["h264"], meta, out), timeout=60).ok
    ff.probe(out, use_cache=False)
    return out


def _fresh(qt):
    page = qt.open("chapter_markers")
    page.chapters.clear()
    page._refresh_tree()
    return page


def _rows(page):
    return [(r["time"], r["title"]) for r in page.chapterRows]


def test_the_page_shows_its_settings(qt):
    _fresh(qt)
    texts = qt.texts("chapter_markers")
    assert "Mark Here" in texts
    assert "Save .vtt" in texts


@pytest.mark.ffmpeg
def test_marked_edited_moved_and_removed(qt, media):
    page = _fresh(qt)
    page.load_file(media["h264"])
    page.new_title_var.set("")
    for at in (0.0, 2.0, 4.0):
        page.scrub.pos_var.set(at)
        page.markHere()
    assert _rows(page) == [("0:00", "Chapter 1"), ("0:02", "Chapter 2"), ("0:04", "Chapter 3")]
    page.scrub.pos_var.set(2.2)
    page.markHere()  # too near one there already
    assert any("already exists" in m for m in qt.messages("warning"))
    assert page.issues  # too short for a description's chapters
    assert not page.editChapter(1, "soon", "Middle")
    assert qt.messages("error")
    assert page.editChapter(1, "3", "Middle")
    assert _rows(page)[1] == ("0:03", "Middle")
    page.selected = 1
    page.moveUp()
    assert page.selected == 0 and _rows(page)[0][1] == "Middle"
    page.removeSelected()
    assert len(page.chapters) == 2
    qt.answer(0)
    page.clearAll()
    assert not page.chapters
    page.new_title_var.set("Chapter")


@pytest.mark.ffmpeg
def test_a_fresh_list_starts_from_the_videos_chapters(qt, chaptered):
    page = _fresh(qt)
    page.load_file(chaptered)
    assert _rows(page) == [("0:00", "Opening"), ("0:02", "Chapter 2"), ("0:04", "Credits")]
    assert "Chapters read from the video: 3" in page.durationText
    assert not qt.messages("error") and not qt.messages("warning")


@pytest.mark.ffmpeg
def test_from_the_video_adds_them_to_a_list_that_has_some(qt, chaptered, media):
    page = _fresh(qt)
    page.load_file(media["h264"])  # no chapters of its own
    page.fromVideo()
    assert qt.messages("info") and not page.chapters
    page._add_chapter(3.0, "My own")
    page.load_file(chaptered)
    assert [c.title for c in page.chapters] == ["My own"]  # a list in progress is left alone
    page.fromVideo()
    assert [c.title for c in page.chapters] == ["Opening", "Chapter 2", "My own", "Credits"]
    page.fromVideo()  # again: nothing twice
    assert len(page.chapters) == 4


@pytest.mark.ffmpeg
def test_the_export_box_saves_the_list(qt, chaptered, tmp_path):
    page = _fresh(qt)
    page.load_file(chaptered)
    out = tmp_path / "chapters.vtt"
    qt.choose_file(str(out))
    page.export.saveVtt()
    text = out.read_text(encoding="utf-8")
    assert text.startswith("WEBVTT") and "Opening" in text and "Credits" in text
    page.export.copyText()
    from PySide6.QtGui import QGuiApplication

    assert QGuiApplication.clipboard().text().startswith("0:00 Opening")


@pytest.mark.ffmpeg
def test_chapters_embedded(qt, media, outdir, monkeypatch):
    page = _fresh(qt)
    page.load_file(media["h264"])
    for secs, title in ((0, "Intro 🎬"), (2, "Middle"), (4, "End")):
        page._add_chapter(float(secs), title)
    out = str(outdir / "with_chapters.mp4")
    monkeypatch.setattr(page, "suggest_output", lambda *a, **k: out)
    page.embed()
    qt.wait_idle(60)
    assert not qt.messages("error") and not qt.messages("warning")
    chaps = ff.capture(
        [ff.ffprobe_path(), "-v", "error", "-show_chapters", "-of", "csv=p=0", out]
    ).stdout
    assert chaps.strip().count("\n") == 2 and "Intro" in chaps
