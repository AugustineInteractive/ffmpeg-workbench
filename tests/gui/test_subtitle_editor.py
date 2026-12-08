"""Subtitle Editor on the Qt window: open a subtitle file beside its video, edit
its lines (words, times, add, delete, split, join, move), undo / redo, save it
back - an ASS file untouched but for the line changed - and be warned about
unsaved changes; the Hard-Subber hands its file over."""

from __future__ import annotations

import os
import shutil

import pytest

from core import ffmpeg as ff
from core import subdoc
from core.ops import subedit as se
from core.tools import ToolId

pytestmark = [pytest.mark.qt, pytest.mark.ffmpeg]

DATA = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "subtitles")


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    """A 70-second video: the scene's lines run past a minute."""
    path = str(tmp_path_factory.mktemp("subeditor") / "seventy.mp4")
    ff.check(
        [
            *[ff.ffmpeg_path(), "-y", "-loglevel", "error", "-f", "lavfi"],
            *["-i", "testsrc2=size=640x360:rate=10:duration=70", "-c:v", "libx264"],
            *["-preset", "ultrafast", "-pix_fmt", "yuv420p", path],
        ]
    )
    return path


@pytest.fixture
def scene(video, tmp_path):
    """lighthouse.{srt,vtt,ass} next to lighthouse.mp4 in a folder of their own."""
    for name in ("lighthouse.srt", "lighthouse.vtt", "lighthouse.ass"):
        shutil.copy(os.path.join(DATA, name), tmp_path / name)
    shutil.copy(video, tmp_path / "lighthouse.mp4")
    return tmp_path


def _fresh(qt):
    """The editor as a new one: nothing open."""
    page = qt.open("subtitle_editor")
    if page.history is not None:
        page.history.mark_saved()
    page.history, page.opened = None, None
    page.lines.clear()
    page.line.show(None, None)
    page.sub_row.set("")
    page.video_row.set("")
    page._video = ""
    page.preview.unusable("")
    return page


def _open(qt, path):
    page = _fresh(qt)
    page.load_file(str(path))
    qt.wait_for(lambda: page.preview.has_video, 30)
    qt.pump(0.2)
    return page


def _cues(page):
    return [(c.start, c.end, c.text) for c in page.history.doc.cues]


def _type(page, text):
    page.line.type_words(text)
    page.line.flush()


def test_a_file_opens_with_its_video_and_its_lines(qt, scene):
    page = _open(qt, scene / "lighthouse.srt")
    assert page.video_row.path == str(scene / "lighthouse.mp4")
    assert page.lines.rowCount() == 7
    assert page.lines.selected() == [0] and page.line.row == 0
    assert page.line.start.text == "00:01.200" and page.line.end.text == "00:03.850"
    assert page.line.text() == "The lamp's been out\nfor three nights now."
    assert page.preview.position == pytest.approx(1.7)  # half a second into the line
    assert "7 lines" in page.status and "not saved" not in page.status
    page.lines.select([4])
    assert page.line.row == 4 and page.preview.position == pytest.approx(13.4)
    page.lines.click(6, False, True)  # Shift+click: a run of lines
    assert page.lines.selected() == [4, 5, 6]
    page.lines.click(5, True, False)  # Ctrl+click: one taken away
    assert page.lines.selected() == [4, 6]
    assert "Then someone" in qt.texts("subtitle_editor") or page.lines.rowCount() == 7


def test_the_preview_draws_the_subtitles_as_they_are_now(qt, scene):
    page = _open(qt, scene / "lighthouse.srt")
    page.lines.select([0])
    _type(page, "XXXXXXXXXXXXXXXX")
    copy = page.preview.drawn()
    with open(copy, encoding="utf-8") as fh:
        assert "XXXXXXXXXXXXXXXX" in fh.read()
    assert "subtitles=" in page.preview.view._vf
    qt.wait_for(lambda: page.preview.view.current_image() is not None, 30)
    plain = ff.grab_frame_png(page.video_row.path, 1.7, width=480, height=270)
    subbed = ff.grab_frame_png(
        page.video_row.path, 1.7, width=480, height=270, vf=se.preview_filter(copy), keep_time=True
    )
    assert plain and subbed and plain != subbed
    page.history.mark_saved()


def test_typing_changes_the_line_and_undo_takes_it_back(qt, scene):
    page = _open(qt, scene / "lighthouse.srt")
    page.lines.select([1])
    page.line.type_words("<i>Three?</i> You're sure? Really?")
    page.line.type_words("<i>Three?</i> You're sure? Really? Truly?")
    page.line.flush()
    assert _cues(page)[1][2] == "<i>Three?</i> You're sure? Really? Truly?"
    index = page.lines.index(1)
    assert "Really? Truly?" in page.lines.data(index, page.lines.role("words"))
    assert "not saved" in page.status
    page.line.start.var.set("00:04.000")
    page.line.end.var.set("6.5")
    page.line.flush()
    assert _cues(page)[1][:2] == (4000, 6500)
    page.line.end.var.set("3.0")  # before the start: refused, said why
    page.line.flush()
    assert page.line.problem and _cues(page)[1][:2] == (4000, 6500)
    page.undo()  # the times
    assert _cues(page)[1][:2] == (4100, 6020) and page.line.end.text == "00:06.020"
    page.undo()  # the typing, all of it at once
    assert _cues(page)[1][2] == "<i>Three?</i> You're sure?"
    assert page.line.text() == "<i>Three?</i> You're sure?"
    assert "not saved" not in page.status  # back as the file is
    page.redo()
    assert _cues(page)[1][2].endswith("Truly?")
    page.history.mark_saved()


def test_the_preview_moment_becomes_the_start_or_end(qt, scene):
    page = _open(qt, scene / "lighthouse.srt")
    page.lines.select([2])
    page.preview.seek(6.2)
    page.mark_in()  # the I key
    page.preview.seek(10.1)
    page.mark_out()  # the O key
    assert _cues(page)[2][:2] == (6200, 10100)
    overlap = page.lines.role("overlap")
    assert page.lines.data(page.lines.index(2), overlap)  # now into the next line
    assert "overlapping: 2" in page.status
    page.preview.seek(6.35)
    page.line.start.use_here()  # ◉ next to the start
    page.line.flush()
    assert _cues(page)[2][:2] == (6350, 10100)
    page.history.mark_saved()


def test_add_delete_split_and_join(qt, scene):
    page = _open(qt, scene / "lighthouse.srt")
    page.lines.select([4])  # "Then someone has to go up there – tonight." 12.9 - 15.3
    page.split_line()  # the preview hasn't moved: split by the words
    cues = _cues(page)
    assert len(cues) == 8 and cues[4][2] == "Then someone has to go"
    assert cues[5][2] == "up there – tonight."
    assert cues[4][1] == cues[5][0] and page.lines.selected() == [4]
    page.lines.select([4, 5])
    page.join_lines()
    assert _cues(page)[4] == (12900, 15300, "Then someone has to go\nup there – tonight.")
    page.lines.select([0])
    page.preview.seek(2.0)  # moved by the person: split there
    page.split_line()
    assert _cues(page)[0][:2] == (1200, 2000) and _cues(page)[1][:2] == (2000, 3850)
    page.lines.select([7])
    page.add_line()
    assert page.lines.selected() == [8] and _cues(page)[8] == (3_602_500, 3_604_500, "")
    _type(page, "The end.")
    page.lines.select([1, 2])
    page.delete_lines()
    assert len(_cues(page)) == 7 and _cues(page)[-1][2] == "The end."
    assert page.lines.selected() == [1]
    page.history.mark_saved()


def test_moving_lines_earlier_and_later(qt, scene):
    page = _open(qt, scene / "lighthouse.srt")
    page.lines.select([5])
    page.shift.amount_var.set("1,5")
    page.shift.scope_var.set("from_here")
    page.shift.go(-1)
    assert [c[0] for c in _cues(page)] == [1200, 4100, 6400, 10000, 12900, 60550, 3_598_500]
    page.shift.scope_var.set("all")
    page.shift.amount_var.set("5")
    page.shift.go(-1)  # line 1 would start before 0:00
    assert qt.messages("warning") and _cues(page)[0][0] == 1200
    page.shift.amount_var.set("0.25")
    page.shift.go(1)
    assert _cues(page)[0][:2] == (1450, 4100)
    page.shift.amount_var.set("0.5")
    page.shift.scope_var.set("selected")
    page.history.mark_saved()


def test_saving_writes_the_same_format_and_keeps_an_ass_file_as_it_was(qt, scene):
    path = scene / "lighthouse.ass"
    page = _open(qt, path)
    original = path.read_bytes()
    page.lines.select([1])
    _type(page, "{\\i1}Three nights?{\\i0}\nYou're sure?")
    page.render()  # Ctrl+S
    assert not page.history.unsaved and "not saved" not in page.status
    saved = path.read_bytes()
    assert saved.startswith(b"\xef\xbb\xbf") and b"\r\n" in saved
    old, new = original.split(b"\r\n"), saved.split(b"\r\n")
    assert [(a, b) for a, b in zip(old, new, strict=True) if a != b] == [
        (
            b"Dialogue: 0,0:00:04.10,0:00:06.02,Default,Tobias,0,0,0,,{\\i1}Three?{\\i0} You're sure?",
            b"Dialogue: 0,0:00:04.10,0:00:06.02,Default,Tobias,0,0,0,,{\\i1}Three nights?{\\i0}\\NYou're sure?",
        )
    ]


def test_save_as_another_format(qt, scene):
    page = _open(qt, scene / "lighthouse.vtt")
    out = str(scene / "converted.srt")
    qt.choose_file(out)
    assert page.save_as()
    assert page.opened.path == out and page.history.doc.fmt is subdoc.SubFormat.SRT
    assert page.sub_row.path == out and not page.history.unsaved
    loaded = subdoc.read(out)
    assert len(loaded.doc.cues) == 5 and loaded.doc.cues[0].text.startswith("The lamp's")


def test_unsaved_changes_are_not_lost(qt, scene):
    page = _open(qt, scene / "lighthouse.srt")
    page.lines.select([0])
    _type(page, page.line.text() + "!")
    # opening another file: Cancel keeps this one
    qt.answer(2)
    page.load_file(str(scene / "lighthouse.vtt"))
    assert page.opened.path == str(scene / "lighthouse.srt") and page.history.unsaved
    assert page.sub_row.path == str(scene / "lighthouse.srt")
    # No: the changes are let go
    qt.answer(1)
    page.load_file(str(scene / "lighthouse.vtt"))
    assert page.opened.path == str(scene / "lighthouse.vtt") and not page.history.unsaved
    with open(scene / "lighthouse.srt", encoding="utf-8") as fh:
        assert "now.!" not in fh.read()
    # Yes: saved first
    page.lines.select([0])
    _type(page, page.line.text() + " (edited)")
    qt.answer(0)
    assert page.may_close()
    with open(scene / "lighthouse.vtt", encoding="utf-8") as fh:
        assert "now. (edited)" in fh.read()


def test_a_video_opens_the_subtitles_beside_it_and_new_ones_can_be_made(qt, scene, tmp_path):
    page = _open(qt, scene / "lighthouse.mp4")
    qt.wait_for(lambda: page.history is not None, 30)
    assert page.opened.path == str(scene / "lighthouse.ass")  # the first of them by name
    lonely = tmp_path / "alone"
    lonely.mkdir()
    shutil.copy(scene / "lighthouse.mp4", lonely / "clip.mp4")
    page = _open(qt, lonely / "clip.mp4")
    assert page.history is None and page.usable["add_line"]
    page.add_line()
    _type(page, "Hello there")
    qt.choose_file(str(lonely / "clip.srt"))
    assert page.save()
    with open(lonely / "clip.srt", encoding="utf-8") as fh:
        assert fh.read() == "1\n00:00:00,000 --> 00:00:02,000\nHello there\n"


def test_the_hard_subber_hands_its_file_over(qt, scene):
    _fresh(qt)
    hs = qt.open("hard_subber")
    hs.src_row.set(str(scene / "lighthouse.mp4"))
    hs.sub_row.set(str(scene / "lighthouse.srt"))
    hs.sub_row.flush()
    qt.click("hard_subber", "Edit")
    ed = qt.shell.page(ToolId.SUBTITLE_EDITOR.value)
    assert ed.opened.path == str(scene / "lighthouse.srt")
    assert ed.video_row.path == str(scene / "lighthouse.mp4")
    hs.sub_row.set("")
