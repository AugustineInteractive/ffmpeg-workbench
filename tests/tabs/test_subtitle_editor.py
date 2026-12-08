"""Subtitle Editor: open a subtitle file beside its video, edit its lines (words,
times, add, delete, split, join, move), undo / redo, save it back - an ASS file
untouched but for the line changed - and be warned about unsaved changes."""

from __future__ import annotations

import os
import shutil

import pytest

from core import ffmpeg as ff
from core import subdoc
from core.ops import subedit as se
from core.tools import ToolId

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]

DATA = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "subtitles")


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    """A 70-second video: the scene's lines run past a minute."""
    path = str(tmp_path_factory.mktemp("subeditor") / "seventy.mp4")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=640x360:rate=10:duration=70",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            path,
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


def _open(ui, path):
    tab = ui.fresh("Subtitle Editor")
    tab.load_file(str(path))
    ui.wait_idle(60)
    ui.wait_for(lambda: tab.preview.has_video, 30)
    ui.pump(0.3)
    return tab


def _choose(ui, tab, *rows):
    tab.lines.select(list(rows))
    ui.pump(0.2)


def _cues(tab):
    return [(c.start, c.end, c.text) for c in tab.history.doc.cues]


def test_a_file_opens_with_its_video_and_its_lines(ui, scene):
    tab = _open(ui, scene / "lighthouse.srt")
    assert tab.video_row.path == str(scene / "lighthouse.mp4")
    assert len(tab.lines.tree.get_children()) == 7
    assert tab.lines.selected() == [0] and tab.line.row == 0
    assert tab.line.start.text == "00:01.200" and tab.line.end.text == "00:03.850"
    assert tab.line.text() == "The lamp's been out\nfor three nights now."
    assert tab.preview.position == pytest.approx(1.7)  # half a second into the line
    assert "7 lines" in tab.status.cget("text") and "not saved" not in tab.status.cget("text")
    _choose(ui, tab, 4)
    assert tab.line.row == 4 and tab.preview.position == pytest.approx(13.4)


def test_the_preview_draws_the_subtitles_as_they_are_now(ui, scene):
    tab = _open(ui, scene / "lighthouse.srt")
    _choose(ui, tab, 0)
    tab.line.words.delete("1.0", "end")
    tab.line.words.insert("1.0", "XXXXXXXXXXXXXXXX")
    tab.line.flush()
    ui.wait_idle(60)
    ui.pump(0.5)
    drawn = [c for c in ui.ffmpeg_commands() if any("subtitles=" in a for a in c)]
    assert drawn, "no frame was drawn with the subtitles"
    copy = tab.preview._files[-1]
    with open(copy, encoding="utf-8") as fh:
        assert "XXXXXXXXXXXXXXXX" in fh.read()
    plain = ff.grab_frame_png(tab.video_row.path, 1.7, width=480, height=270)
    subbed = ff.grab_frame_png(
        tab.video_row.path, 1.7, width=480, height=270, vf=se.preview_filter(copy), keep_time=True
    )
    assert plain and subbed and plain != subbed
    tab.history.mark_saved()


def test_typing_changes_the_line_and_undo_takes_it_back(ui, scene):
    tab = _open(ui, scene / "lighthouse.srt")
    _choose(ui, tab, 1)
    tab.line.words.insert("end", " Really?")
    ui.pump(0.05)
    tab.line.words.insert("end", " Truly?")
    tab.line.flush()
    assert _cues(tab)[1][2] == "<i>Three?</i> You're sure? Really? Truly?"
    assert "Really? Truly?" in tab.lines.tree.item("1", "values")[3]
    assert "not saved" in tab.status.cget("text")
    tab.line.start.var.set("00:04.000")
    tab.line.end.var.set("6.5")
    tab.line.flush()
    assert _cues(tab)[1][:2] == (4000, 6500)
    tab.line.end.var.set("3.0")  # before the start: refused, said why
    tab.line.flush()
    assert tab.line.problem.cget("text") and _cues(tab)[1][:2] == (4000, 6500)
    tab.undo()  # the times
    assert _cues(tab)[1][:2] == (4100, 6020) and tab.line.end.text == "00:06.020"
    tab.undo()  # the typing, all of it at once
    assert _cues(tab)[1][2] == "<i>Three?</i> You're sure?"
    assert tab.line.text() == "<i>Three?</i> You're sure?"
    assert "not saved" not in tab.status.cget("text")  # back as the file is
    tab.redo()
    assert _cues(tab)[1][2].endswith("Truly?")
    tab.history.mark_saved()


def test_the_preview_moment_becomes_the_start_or_end(ui, scene):
    tab = _open(ui, scene / "lighthouse.srt")
    _choose(ui, tab, 2)
    tab.preview.seek(6.2)
    tab.mark_in()  # the I key
    tab.preview.seek(10.1)
    tab.mark_out()  # the O key
    assert _cues(tab)[2][:2] == (6200, 10100)
    assert tab.lines.tree.item("2", "values")[0] == "⚠ 3"  # now into the next line
    assert "overlapping: 2" in tab.status.cget("text")
    tab.preview.seek(6.35)
    tab.line.start.use_here()  # ◉ next to the start
    tab.line.flush()
    assert _cues(tab)[2][:2] == (6350, 10100)
    tab.history.mark_saved()


def test_add_delete_split_and_join(ui, scene):
    tab = _open(ui, scene / "lighthouse.srt")
    _choose(ui, tab, 4)  # "Then someone has to go up there – tonight." 12.9 - 15.3
    tab.split_line()  # the preview hasn't moved: split by the words
    cues = _cues(tab)
    assert (
        len(cues) == 8
        and cues[4][2] == "Then someone has to go"
        and cues[5][2] == ("up there – tonight.")
    )
    assert cues[4][1] == cues[5][0] and tab.lines.selected() == [4]
    _choose(ui, tab, 4, 5)
    tab.join_lines()
    assert _cues(tab)[4] == (12900, 15300, "Then someone has to go\nup there – tonight.")
    _choose(ui, tab, 0)
    tab.preview.seek(2.0)  # moved by the person: split there
    tab.split_line()
    assert _cues(tab)[0][:2] == (1200, 2000) and _cues(tab)[1][:2] == (2000, 3850)
    _choose(ui, tab, 7)
    tab.add_line()
    assert tab.lines.selected() == [8] and _cues(tab)[8] == (3_602_500, 3_604_500, "")
    tab.line.words.insert("1.0", "The end.")
    tab.line.flush()
    _choose(ui, tab, 1, 2)
    tab.delete_lines()
    assert len(_cues(tab)) == 7 and _cues(tab)[-1][2] == "The end."
    assert tab.lines.selected() == [1]
    tab.history.mark_saved()


def test_moving_lines_earlier_and_later(ui, scene):
    tab = _open(ui, scene / "lighthouse.srt")
    _choose(ui, tab, 5)
    tab.shift.amount_var.set("1,5")
    tab.shift.scope_var.set("from_here")
    tab.shift._go(-1)
    assert [c[0] for c in _cues(tab)] == [1200, 4100, 6400, 10000, 12900, 60550, 3_598_500]
    tab.shift.scope_var.set("all")
    tab.shift.amount_var.set("5")
    tab.shift._go(-1)  # line 1 would start before 0:00
    assert ui.dialogs.warnings() and _cues(tab)[0][0] == 1200
    tab.shift.amount_var.set("0.25")
    tab.shift._go(1)
    assert _cues(tab)[0][:2] == (1450, 4100)
    tab.history.mark_saved()


def test_saving_writes_the_same_format_and_keeps_an_ass_file_as_it_was(ui, scene):
    path = scene / "lighthouse.ass"
    tab = _open(ui, path)
    original = path.read_bytes()
    _choose(ui, tab, 1)
    tab.line.words.delete("1.0", "end")
    tab.line.words.insert("1.0", "{\\i1}Three nights?{\\i0}\nYou're sure?")
    tab.line.flush()
    tab.render()  # Ctrl+S
    ui.pump(0.2)
    assert not tab.history.unsaved and "not saved" not in tab.status.cget("text")
    saved = path.read_bytes()
    assert saved.startswith(b"\xef\xbb\xbf") and b"\r\n" in saved
    old, new = original.split(b"\r\n"), saved.split(b"\r\n")
    assert [(a, b) for a, b in zip(old, new, strict=True) if a != b] == [
        (
            b"Dialogue: 0,0:00:04.10,0:00:06.02,Default,Tobias,0,0,0,,{\\i1}Three?{\\i0} You're sure?",
            b"Dialogue: 0,0:00:04.10,0:00:06.02,Default,Tobias,0,0,0,,{\\i1}Three nights?{\\i0}\\NYou're sure?",
        )
    ]


def test_save_as_another_format(ui, scene):
    tab = _open(ui, scene / "lighthouse.vtt")
    out = str(scene / "converted.srt")
    ui.answer_save_as(out)
    assert tab.save_as()
    ui.pump(0.5)
    assert tab.opened.path == out and tab.history.doc.fmt is subdoc.SubFormat.SRT
    assert tab.sub_row.path == out and not tab.history.unsaved
    loaded = subdoc.read(out)
    assert len(loaded.doc.cues) == 5 and loaded.doc.cues[0].text.startswith("The lamp's")


def test_unsaved_changes_are_not_lost(ui, scene):
    tab = _open(ui, scene / "lighthouse.srt")
    _choose(ui, tab, 0)
    tab.line.words.insert("end", "!")
    tab.line.flush()
    # opening another file: Cancel keeps this one
    ui.answer("askyesnocancel", None)
    tab.load_file(str(scene / "lighthouse.vtt"))
    ui.pump(0.6)
    assert tab.opened.path == str(scene / "lighthouse.srt") and tab.history.unsaved
    assert tab.sub_row.path == str(scene / "lighthouse.srt")
    # quitting asks too: staying keeps the app open
    ui.answer("askyesnocancel", None)
    ui.app.quit_app()
    assert ui.app.winfo_exists() and tab.history.unsaved
    # No: the changes are let go
    ui.answer("askyesnocancel", False)
    tab.load_file(str(scene / "lighthouse.vtt"))
    ui.pump(0.6)
    assert tab.opened.path == str(scene / "lighthouse.vtt") and not tab.history.unsaved
    with open(scene / "lighthouse.srt", encoding="utf-8") as fh:
        assert "now.!" not in fh.read()
    # Yes: saved first
    _choose(ui, tab, 0)
    tab.line.words.insert("end", " (edited)")
    tab.line.flush()
    ui.answer("askyesnocancel", True)
    assert tab.may_close()
    with open(scene / "lighthouse.vtt", encoding="utf-8") as fh:
        assert "now. (edited)" in fh.read()


def test_a_video_opens_the_subtitles_beside_it_and_new_ones_can_be_made(ui, scene, tmp_path):
    tab = _open(ui, scene / "lighthouse.mp4")
    ui.wait_for(lambda: tab.history is not None, 30)
    assert tab.opened.path == str(scene / "lighthouse.ass")  # the first of them by name
    lonely = tmp_path / "alone"
    lonely.mkdir()
    shutil.copy(scene / "lighthouse.mp4", lonely / "clip.mp4")
    tab = _open(ui, lonely / "clip.mp4")
    assert tab.history is None and str(tab.buttons["add_line"].cget("state")) == "normal"
    tab.add_line()
    tab.line.words.insert("1.0", "Hello there")
    tab.line.flush()
    ui.answer_save_as(str(lonely / "clip.srt"))
    assert tab.save()
    with open(lonely / "clip.srt", encoding="utf-8") as fh:
        assert fh.read() == "1\n00:00:00,000 --> 00:00:02,000\nHello there\n"


def test_the_hard_subber_hands_its_file_over(ui, scene):
    hs = ui.fresh("Hard-Subber")
    hs.src_var.set(str(scene / "lighthouse.mp4"))
    hs.sub_row.set(str(scene / "lighthouse.srt"))
    ui.pump(0.6)
    ui.click_text(hs, "Edit")
    ui.wait_idle(60)
    ed = ui.app.page(ToolId.SUBTITLE_EDITOR)
    assert ed.opened.path == str(scene / "lighthouse.srt")
    assert ed.video_row.path == str(scene / "lighthouse.mp4")
