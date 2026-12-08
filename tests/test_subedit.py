"""The Subtitle Editor's edits (core/ops/subedit.py): times, words, adding,
deleting, splitting, joining and moving lines, overlaps, undo / redo, saving,
the preview filter and finding the files that go together."""

from __future__ import annotations

import os
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core import subdoc as sd
from core.errors import InputError
from core.ops import subedit as se
from core.subdoc import SubDoc, SubFormat, cue

DATA = os.path.join(os.path.dirname(__file__), "data", "subtitles")


def _doc(*spans: tuple[int, int], fmt: SubFormat = SubFormat.SRT) -> SubDoc:
    return SubDoc(fmt, tuple(cue(a, b, f"line {n}") for n, (a, b) in enumerate(spans, 1)))


def _spans(doc: SubDoc) -> list[tuple[int, int]]:
    return [(c.start, c.end) for c in doc.cues]


def _ass() -> SubDoc:
    return sd.read(os.path.join(DATA, "lighthouse.ass")).doc


# ── One line ─────────────────────────────────────────────────────────────────


def test_times_and_text_change_one_line():
    doc = _doc((0, 1000), (2000, 3000))
    doc = se.set_times(doc, 1, 1500, 2500)
    doc = se.set_text(doc, 0, "new words\r\nand a second row\n")
    assert _spans(doc) == [(0, 1000), (1500, 2500)]
    assert doc.cues[0].text == "new words\nand a second row"


@pytest.mark.parametrize(("start", "end"), [(1000, 1000), (2000, 1000), (-5, 100)])
def test_the_end_must_come_after_the_start(start, end):
    with pytest.raises(InputError):
        se.set_times(_doc((0, 1000)), 0, start, end)


def test_an_edit_that_changes_nothing_keeps_the_same_document():
    doc = _doc((0, 1000))
    assert se.set_times(doc, 0, 0, 1000) is doc
    assert se.set_text(doc, 0, "line 1") is doc


def test_a_row_that_isnt_there_is_refused():
    with pytest.raises(InputError):
        se.set_text(_doc((0, 1000)), 3, "x")


# ── Adding and deleting ──────────────────────────────────────────────────────


def test_a_new_line_fills_the_gap_after_the_chosen_one():
    doc, row = se.add_after(_doc((0, 1000), (1800, 3000)), 0)
    assert row == 1 and _spans(doc) == [(0, 1000), (1000, 1800), (1800, 3000)]
    assert doc.cues[1].text == ""


def test_a_new_line_lasts_two_seconds_when_theres_room_or_no_room():
    doc, row = se.add_after(_doc((0, 1000), (9000, 9500)), 0)
    assert doc.cues[row].duration == se.NEW_LENGTH
    doc, row = se.add_after(_doc((0, 1000), (1100, 2000)), 0)  # the next starts at once
    assert doc.cues[row].duration == se.NEW_LENGTH
    doc, row = se.add_after(_doc((0, 1000)), None)  # at the end
    assert row == 1 and _spans(doc)[1] == (1000, 3000)
    doc, row = se.add_after(SubDoc(SubFormat.SRT), None)  # the first line of an empty file
    assert row == 0 and _spans(doc) == [(0, se.NEW_LENGTH)]


def test_a_new_ass_line_takes_the_style_of_the_one_before():
    doc = _ass()
    doc, row = se.add_after(doc, 4)  # after the Italics line
    doc = se.set_text(doc, row, "Copy that.")
    text = sd.render(doc)
    assert "Dialogue: 0,0:00:12.48,0:00:14.48,Italics,Radio,0,0,0,,Copy that." in text


def test_deleting_keeps_the_comments_that_came_before():
    doc = _ass()
    first_comment = doc.cues[0].before
    doc = se.delete(doc, [0, 1])
    assert len(doc.cues) == 5 and doc.cues[0].before == first_comment
    assert "=== Scene 1: the harbour ===" in sd.render(doc)
    gone = se.delete(doc, range(len(doc.cues)))
    text = sd.render(gone)
    assert "Dialogue:" not in text and "TODO check timing" in text and "[Fonts]" in text


# ── Splitting and joining ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("text", "halves"),
    [
        ("one row\nanother row", ("one row", "another row")),
        ("a b\nc d\ne f g h", ("a b\nc d", "e f g h")),
        ("Then someone has to go", ("Then someone", "has to go")),
        ("Coastguard to North Point, do you read?", ("Coastguard to North Point,", "do you read?")),
        ("{\\an8}Wait... listen.", ("{\\an8}Wait...", "{\\an8}listen.")),
        ("{\\i1}one two{\\i0} three", ("{\\i1}one two{\\i0}", "{\\i1}three")),
        ("Word", ("Word", "")),
    ],
)
def test_text_splits_near_its_middle(text, halves):
    assert se.split_text(text) == halves


def test_a_line_splits_at_the_preview_moment_or_by_its_words():
    doc = SubDoc(SubFormat.SRT, (cue(1000, 3000, "aaaa bbbb"),))
    at_preview = se.split(doc, 0, 2500)
    assert _spans(at_preview) == [(1000, 2500), (2500, 3000)]
    assert [c.text for c in at_preview.cues] == ["aaaa", "bbbb"]
    by_words = se.split(doc, 0, 9999)  # the preview is elsewhere
    assert _spans(by_words) == [(1000, 2000), (2000, 3000)]


def test_a_very_short_line_cant_be_split():
    with pytest.raises(InputError):
        se.split(_doc((0, 150)), 0)


def test_splitting_an_ass_line_keeps_its_style_on_both_halves():
    doc = se.split(_ass(), 4, None)  # the Italics line
    text = sd.render(doc)
    assert "0:00:10.00,0:00:11.70,Italics,Radio,0,0,0,,Coastguard to North Point,\n" in text
    assert "\nDialogue: 0,0:00:11.70,0:00:12.48,Italics,Radio,0,0,0,,do you read?" in text
    assert text.count("TODO check timing") == 1


def test_joining_makes_one_line_of_neighbours():
    doc = _doc((0, 1000), (1200, 2000), (2500, 3000))
    joined, row = se.join(doc, [1])  # one row: it and the next
    assert row == 1 and _spans(joined) == [(0, 1000), (1200, 3000)]
    assert joined.cues[1].text == "line 2\nline 3"
    joined, row = se.join(doc, [0, 1, 2])
    assert row == 0 and _spans(joined) == [(0, 3000)]
    with pytest.raises(InputError):
        se.join(doc, [0, 2])
    with pytest.raises(InputError):
        se.join(doc, [2])  # nothing after the last


# ── Moving lines ─────────────────────────────────────────────────────────────


def test_shift_moves_the_chosen_lines_or_all():
    doc = _doc((1000, 2000), (3000, 4000), (5000, 6000))
    assert _spans(se.shift(doc, [1], 500)) == [(1000, 2000), (3500, 4500), (5000, 6000)]
    assert _spans(se.shift(doc, None, -1000)) == [(0, 1000), (2000, 3000), (4000, 5000)]
    assert se.shift(doc, None, 0) is doc


def test_shift_refuses_to_go_before_the_start():
    doc = _doc((1000, 2000), (3000, 4000))
    with pytest.raises(InputError):
        se.shift(doc, None, -1500)
    assert _spans(se.shift(doc, [1], -1500)) == [(1000, 2000), (1500, 2500)]
    with pytest.raises(InputError):
        se.shift(doc, None, se.MAX_SHIFT + 1)


@pytest.mark.parametrize(
    ("scope", "selected", "want"),
    [("selected", [3, 1], [1, 3]), ("from_here", [2, 4], [2, 3, 4, 5]), ("all", [], None)],
)
def test_which_rows_a_shift_moves(scope, selected, want):
    assert se.rows_to_shift(scope, selected, 6) == want


def test_a_shift_of_the_selection_needs_one():
    with pytest.raises(InputError):
        se.rows_to_shift("selected", [], 6)


@given(
    st.lists(st.tuples(st.integers(0, 10**7), st.integers(1, 10**5)), max_size=20),
    st.integers(-(10**6), 10**6),
)
def test_shifting_there_and_back_changes_nothing(spans, by):
    doc = _doc(*((a, a + n) for a, n in spans))
    try:
        moved = se.shift(doc, None, by)
    except InputError:
        return
    assert se.shift(moved, None, -by) == doc


# ── Overlaps and the line at a moment ────────────────────────────────────────


def test_overlapping_lines_are_found():
    doc = _doc((0, 1000), (900, 2000), (2000, 3000), (5000, 9000), (6000, 7000))
    assert se.overlapping(doc) == {0, 1, 3, 4}


def test_ass_lines_in_other_styles_may_overlap():
    doc = _ass()
    assert se.overlapping(doc) == frozenset()  # the sign is in a lane of its own
    late = se.set_times(doc, 0, 1200, 4500)  # into Tobias's line
    assert se.overlapping(late) == {0, 1}


def test_the_line_shown_at_a_moment():
    doc = _doc((0, 1000), (2000, 3000))
    assert se.row_at(doc, 500) == 0 and se.row_at(doc, 1500) is None and se.row_at(doc, 2000) == 1


# ── Undo and redo ────────────────────────────────────────────────────────────


def test_undo_and_redo_step_through_the_changes():
    first = _doc((0, 1000))
    h = se.History(first)
    second = se.set_text(first, 0, "two")
    third = se.set_text(second, 0, "three")
    assert h.change(second) and h.change(third)
    assert not h.change(third)  # the same document: nothing to remember
    assert h.undo() and h.doc is second
    assert h.undo() and h.doc is first and not h.can_undo
    assert h.redo() and h.doc is second and h.can_redo
    h.change(se.set_text(second, 0, "other"))
    assert not h.can_redo  # a new change forgets what was undone


def test_typing_in_one_box_is_one_step():
    doc = _doc((0, 1000))
    h = se.History(doc)
    for text in ("a", "ab", "abc"):
        h.change(se.set_text(h.doc, 0, text), tag=("text", 0))
    h.change(se.set_times(h.doc, 0, 0, 900), tag=("times", 0))
    assert h.undo() and h.doc.cues[0].text == "abc"
    assert h.undo() and h.doc is doc


def test_unsaved_follows_the_saved_version():
    doc = _doc((0, 1000))
    h = se.History(doc)
    assert not h.unsaved
    h.change(se.set_text(doc, 0, "x"))
    assert h.unsaved
    h.mark_saved()
    assert not h.unsaved
    h.undo()
    assert h.unsaved  # the file holds "x" now
    h.redo()
    assert not h.unsaved


# ── Saving ───────────────────────────────────────────────────────────────────


def test_save_to_writes_the_format_its_name_says(tmp_path):
    loaded = sd.read(os.path.join(DATA, "lighthouse.ass"))
    out, opened = se.save_to(loaded.doc, str(tmp_path / "as.srt"), loaded.form)
    assert out.fmt is SubFormat.SRT and opened.path.endswith("as.srt")
    with open(opened.path, "rb") as fh:
        raw = fh.read()
    assert raw.startswith(b"\xef\xbb\xbf1\r\n00:00:01,200 --> 00:00:03,850\r\n")
    with pytest.raises(InputError):
        se.save_to(loaded.doc, str(tmp_path / "as.txt"), loaded.form)


@pytest.mark.ffmpeg
@pytest.mark.parametrize("name", ["lighthouse.srt", "lighthouse.vtt", "lighthouse.ass"])
def test_ffmpeg_reads_the_edited_files(tmp_path, name):
    """Edited, saved, and read by FFmpeg (as the Hard-Subber will): every line is there."""
    from core import ffmpeg as ff

    loaded = sd.read(os.path.join(DATA, name))
    doc = se.shift(loaded.doc, None, 250)
    doc, row = se.add_after(doc, 0)
    doc = se.set_text(doc, row, "A brand new line, with commas, and {braces}")
    doc = se.split(doc, 3, None)
    out = str(tmp_path / name)
    se.save_to(doc, out, loaded.form)
    srt = str(tmp_path / "check.srt")
    ff.check([ff.ffmpeg_path(), "-y", "-loglevel", "error", "-i", out, srt])
    back = sd.read(srt).doc
    assert len(back.cues) == len(doc.cues)
    assert sorted(c.start for c in back.cues) == sorted(
        round(c.start, -1) if doc.fmt is SubFormat.ASS else c.start for c in doc.cues
    )


# ── The preview, and files that go together ──────────────────────────────────


def test_the_preview_draws_ass_in_its_own_styles_and_srt_like_the_hard_subber():
    assert se.preview_filter("/tmp/a.ass").startswith("ass=")
    srt = se.preview_filter("/tmp/a.srt")
    assert srt.startswith("subtitles=") and "FontName=Open Sans" in srt


def test_the_preview_shows_a_line_a_little_way_in():
    assert se.preview_moment(cue(1000, 1200, "")) == pytest.approx(1.1)
    assert se.preview_moment(cue(1000, 9000, "")) == pytest.approx(1.5)


def test_subtitles_and_their_video_find_each_other(tmp_path):
    for name in ("film.mkv", "film.en.srt", "film.srt", "other.ass", "film.txt"):
        (tmp_path / name).write_text("")
    assert se.subtitles_beside(str(tmp_path / "film.mkv")) == str(tmp_path / "film.srt")
    os.remove(tmp_path / "film.srt")
    assert se.subtitles_beside(str(tmp_path / "film.mkv")) == str(tmp_path / "film.en.srt")
    assert se.video_beside(str(tmp_path / "film.en.srt")) == str(tmp_path / "film.mkv")
    assert se.video_beside(str(tmp_path / "other.ass")) is None


def test_lines_from_a_file_keep_their_place_after_edits():
    doc = _ass()
    edited = se.set_text(doc, 2, "NORTH POINT")
    assert edited.cues[0] is doc.cues[0] and edited.cues[2] != doc.cues[2]
    assert replace(edited.cues[2], text=doc.cues[2].text).untouched
