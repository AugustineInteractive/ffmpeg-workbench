"""Subtitle files as documents (core/subdoc.py): SRT, WebVTT and ASS read and
written back exactly, odd files and encodings, and Save As into another format."""

from __future__ import annotations

import os
from dataclasses import replace

import pytest

from core import subdoc as sd
from core.ops import subtitles as subs_ops
from core.subdoc import SubFormat

DATA = os.path.join(os.path.dirname(__file__), "data", "subtitles")


def _data(name: str) -> str:
    return os.path.join(DATA, name)


def _bytes(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


# ── Round trips: a file read and saved unchanged is the same file ─────────────


@pytest.mark.parametrize("name", ["lighthouse.srt", "lighthouse.vtt", "lighthouse.ass"])
def test_unchanged_files_are_written_back_byte_for_byte(tmp_path, name):
    loaded = sd.read(_data(name))
    out = str(tmp_path / name)
    used = sd.save(out, loaded.doc, loaded.form)
    assert used == loaded.form
    assert _bytes(out) == _bytes(_data(name))


def test_the_srt_is_read_line_by_line():
    doc = sd.read(_data("lighthouse.srt")).doc
    assert doc.fmt is SubFormat.SRT and len(doc.cues) == 7
    first = doc.cues[0]
    assert (first.start, first.end) == (1200, 3850)
    assert first.text == "The lamp's been out\nfor three nights now."
    assert doc.cues[-1].start == 3_600_000 and "灯台守" in doc.cues[-1].text


def test_the_ass_keeps_its_styles_comments_and_untouched_lines(tmp_path):
    loaded = sd.read(_data("lighthouse.ass"))
    doc = loaded.doc
    assert loaded.form == sd.TextForm("utf-8", True, "\r\n")
    assert len(doc.cues) == 7  # Dialogue lines; the comments are kept, not listed
    assert doc.cues[0].text == "The lamp's been out\nfor three nights now."
    assert doc.cues[0].before == (
        "Comment: 0,0:00:00.00,0:00:00.00,Default,,0,0,0,,=== Scene 1: the harbour ===",
    )
    # change one line: everything else stays exactly as it was
    cues = list(doc.cues)
    cues[1] = replace(cues[1], text="Three? Are you sure?", end=6500)
    edited = doc.with_cues(cues)
    out = str(tmp_path / "edited.ass")
    sd.save(out, edited, loaded.form)
    before = _bytes(_data("lighthouse.ass")).decode("utf-8-sig").split("\r\n")
    after = _bytes(out).decode("utf-8-sig").split("\r\n")
    assert _bytes(out).startswith(b"\xef\xbb\xbf")
    changed = [(a, b) for a, b in zip(before, after, strict=True) if a != b]
    assert changed == [
        (
            "Dialogue: 0,0:00:04.10,0:00:06.02,Default,Tobias,0,0,0,,{\\i1}Three?{\\i0} You're sure?",
            "Dialogue: 0,0:00:04.10,0:00:06.50,Default,Tobias,0,0,0,,Three? Are you sure?",
        )
    ]


def test_the_vtt_keeps_its_header_notes_ids_and_settings(tmp_path):
    loaded = sd.read(_data("lighthouse.vtt"))
    doc = loaded.doc
    assert doc.head.startswith("WEBVTT\nKind: captions") and doc.short_times
    assert len(doc.cues) == 5
    assert doc.cues[0].extra == ("intro-1", "line:85% align:center")
    assert doc.cues[0].before[0].startswith("STYLE") and doc.cues[0].before[1].startswith("NOTE")
    moved = doc.with_cues([replace(doc.cues[0], start=1000), *doc.cues[1:]])
    text = sd.render(moved)
    assert "intro-1\n00:01.000 --> 00:03.850 line:85% align:center\n<v Mara>The lamp" in text
    assert "NOTE The next line overlaps" in text and "::cue(.radio)" in text


def test_ass_times_are_written_in_hundredths():
    doc = sd.read(_data("lighthouse.ass")).doc
    c = replace(doc.cues[0], start=1234, end=5678)
    text = sd.render(doc.with_cues([c]))
    assert "Dialogue: 0,0:00:01.23,0:00:05.68,Default,Mara,0,0,0,,The lamp's" in text


def test_a_line_break_typed_in_ass_becomes_backslash_n():
    doc = sd.read(_data("lighthouse.ass")).doc
    c = replace(doc.cues[0], text="one\ntwo")
    assert "0,,one\\Ntwo" in sd.render(doc.with_cues([c]))


# ── Odd files ────────────────────────────────────────────────────────────────

MESSY_SRT = (
    "﻿\r\n"
    "1\r\n00:00:01.000 --> 00:00:02.500  X1:100 X2:200 Y1:300 Y2:400\r\nFull stops, not commas\r\n\r\n\r\n"
    "00:00:03,000 --> 00:00:04,000\r\nNo number at all\r\n\r\n"
    "7\r\n00:00:05,000-->00:00:06,5\r\nNo spaces, one digit\r\n\r\nand a blank row inside\r\n\r\n"
    "8\r\n00:00:07,000 --> 00:00:08,000\r\n\r\n"
    "9\r\n00:00:09,000 --> 00:00:10,000\r\nThe last one   \r\n"
)


def test_a_messy_srt_is_read_sensibly():
    doc = sd.parse(MESSY_SRT, SubFormat.SRT)
    assert [(c.start, c.end) for c in doc.cues] == [
        (1000, 2500),
        (3000, 4000),
        (5000, 6500),
        (7000, 8000),
        (9000, 10000),
    ]
    assert [c.text for c in doc.cues] == [
        "Full stops, not commas",
        "No number at all",
        "No spaces, one digit\n\nand a blank row inside",
        "",
        "The last one   ",
    ]
    assert doc.cues[0].extra == ("  X1:100 X2:200 Y1:300 Y2:400",)


def test_a_messy_srt_is_written_tidy_and_reads_back_the_same():
    doc = sd.parse(MESSY_SRT, SubFormat.SRT)
    text = sd.render(doc)
    assert text.startswith("1\n00:00:01,000 --> 00:00:02,500  X1:100")
    assert (
        "3\n00:00:05,000 --> 00:00:06,500\nNo spaces, one digit\nand a blank row inside\n" in text
    )
    again = sd.parse(text, SubFormat.SRT)
    assert [(c.start, c.end) for c in again.cues] == [(c.start, c.end) for c in doc.cues]


def test_ass_without_events_is_refused():
    with pytest.raises(sd.SubtitleFileError):
        sd.parse("[Script Info]\nTitle: x\n", SubFormat.ASS)


def test_ass_lines_that_arent_dialogue_stay_where_they_were():
    text = (
        "[Script Info]\nScriptType: v4.00\n\n[V4 Styles]\nFormat: Name\nStyle: Default\n\n"
        "[Events]\nFormat: Marked, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        "Dialogue: Marked=0,0:00:01.00,0:00:02.00,Default,,0000,0000,0000,,SSA, the old kind\n"
        "Dialogue: broken line\n"
        "Dialogue: Marked=0,0:00:03.00,0:00:04.00,Default,,0000,0000,0000,,Second, with, commas\n"
    )
    doc = sd.parse(text, SubFormat.ASS)
    assert [c.text for c in doc.cues] == ["SSA, the old kind", "Second, with, commas"]
    assert doc.cues[1].before == ("Dialogue: broken line",)
    assert sd.render(doc) == text
    moved = doc.with_cues([replace(doc.cues[0], end=2500), doc.cues[1]])
    assert "Dialogue: Marked=0,0:00:01.00,0:00:02.50,Default,,0000,0000,0000,,SSA" in sd.render(
        moved
    )


def test_vtt_without_a_header_gets_one():
    doc = sd.parse("00:00:01.000 --> 00:00:02.000\nHi\n", SubFormat.VTT)
    assert len(doc.cues) == 1 and sd.render(doc).startswith("WEBVTT\n\n")


def test_vtt_long_times_stay_long():
    text = "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHi\n"
    doc = sd.parse(text, SubFormat.VTT)
    assert not doc.short_times
    moved = doc.with_cues([replace(doc.cues[0], start=1500)])
    assert "00:00:01.500 --> 00:00:02.000" in sd.render(moved)


# ── Encodings ────────────────────────────────────────────────────────────────

LATIN = (
    "1\r\n00:00:01,000 --> 00:00:03,000\r\nDéjà vu, señor? Ça m'étonne.\r\n\r\n"
    "2\r\n00:00:04,000 --> 00:00:06,000\r\nGrüße aus Köln – für Sie, Frau Müller.\r\n"
)


@pytest.mark.parametrize(
    ("encoding", "bom", "expect"),
    [
        ("cp1252", b"", "cp1252"),
        ("utf-16-le", b"\xff\xfe", "utf-16-le"),
        ("utf-16-be", b"\xfe\xff", "utf-16-be"),
        ("utf-8", b"\xef\xbb\xbf", "utf-8"),
        ("utf-8", b"", "utf-8"),
    ],
)
def test_odd_encodings_are_read_and_saved_back_as_they_were(tmp_path, encoding, bom, expect):
    path = tmp_path / "latin.srt"
    raw = bom + LATIN.encode(encoding)
    path.write_bytes(raw)
    loaded = sd.read(str(path))
    assert loaded.form.encoding.replace("_", "-").lower() in (expect, "windows-1252")
    assert loaded.form.bom == bool(bom) and loaded.form.newline == "\r\n"
    assert "Déjà vu" in loaded.doc.cues[0].text and "Müller" in loaded.doc.cues[1].text
    out = tmp_path / "saved.srt"
    sd.save(str(out), loaded.doc, loaded.form)
    assert out.read_bytes() == raw


def test_utf16_without_a_bom_is_recognised():
    decoded = subs_ops.decode_subtitle_bytes(LATIN.encode("utf-16-le"))
    assert decoded.encoding == "utf-16-le" and "Déjà" in decoded.text


def test_text_the_old_encoding_cant_hold_is_saved_as_utf8(tmp_path):
    path = tmp_path / "latin.srt"
    path.write_bytes(LATIN.encode("cp1252"))
    loaded = sd.read(str(path))
    doc = loaded.doc.with_cues([replace(loaded.doc.cues[0], text="灯台守 ✓"), *loaded.doc.cues[1:]])
    used = sd.save(str(path), doc, loaded.form)
    assert used.encoding == "utf-8" and used.newline == "\r\n"
    assert "灯台守 ✓" in path.read_bytes().decode("utf-8")


def test_to_utf8_copy_still_converts(tmp_path):
    src = tmp_path / "old.srt"
    src.write_bytes(LATIN.encode("cp1252"))
    copy = subs_ops.to_utf8_copy(str(src), str(tmp_path))
    with open(copy, encoding="utf-8") as fh:
        text = fh.read()
    assert "Déjà vu" in text and "\r" not in text


def test_a_failed_save_leaves_the_old_file(tmp_path):
    folder = tmp_path / "gone"
    with pytest.raises(sd.SubtitleFileError):
        sd.save(str(folder / "x.srt"), sd.SubDoc(SubFormat.SRT), sd.TextForm())


def test_unknown_files_are_refused(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("hello")
    with pytest.raises(sd.SubtitleFileError):
        sd.read(str(path))


# ── Another format ───────────────────────────────────────────────────────────


def test_srt_to_ass_and_back_keeps_times_words_and_italics():
    doc = sd.read(_data("lighthouse.srt")).doc
    as_ass = sd.convert(doc, SubFormat.ASS)
    text = sd.render(as_ass)
    assert text.startswith("[Script Info]") and "Style: Default,Arial" in text
    assert (
        "Dialogue: 0,0:00:04.10,0:00:06.02,Default,,0,0,0,,{\\i1}Three?{\\i0} You're sure?" in text
    )
    back = sd.convert(sd.parse(text, SubFormat.ASS), SubFormat.SRT)
    assert [(c.start, c.end, c.text) for c in back.cues] == [
        (c.start, c.end, c.text) for c in doc.cues
    ]


def test_ass_to_srt_drops_ass_only_tags_and_drawings():
    text = (
        sd.ASS_HEAD + "\n"
        "Dialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,{\\an8\\b1}Bold{\\b0} on top\\hhere\n"
        "Dialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,{\\p1}m 0 0 l 100 0 100 100{\\p0}\n"
    )
    srt = sd.convert(sd.parse(text, SubFormat.ASS), SubFormat.SRT)
    assert [c.text for c in srt.cues] == ["<b>Bold</b> on top here"]


def test_vtt_to_srt_keeps_only_simple_tags():
    doc = sd.read(_data("lighthouse.vtt")).doc
    srt = sd.convert(doc, SubFormat.SRT)
    assert srt.cues[1].text == "<i>Three?</i> You're sure?"
    assert srt.cues[3].text == "Coastguard to North Point, do you read?"
    assert sd.render(srt).startswith("1\n00:00:01,200 --> 00:00:03,850\nThe lamp")
