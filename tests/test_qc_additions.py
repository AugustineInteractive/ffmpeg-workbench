"""Pure helpers behind 1.3.4's additions: subtitle conversion and timing,
black / frozen stretches, EDL lists, stereo width, kept metadata, low priority."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from core import metaclean as mc
from core import proc
from core.ops import dynamics as dyn
from core.ops import scenes
from core.ops import subconvert as sc

SRT = "1\n00:00:01,000 --> 00:00:02,500\nHello <i>there</i>\n\n2\n00:00:03,000 --> 00:00:04,000\nSecond\n"


def test_lrc_reads_offsets_repeats_and_gaps():
    lrc = "[ar:x]\n[offset:+500]\n[00:01.50][00:20.00]One <b>two</b>\n[00:04.00]Three\n[00:06.00]\n"
    blocks = sc._srt_blocks(sc.lrc_to_srt(lrc))
    assert [(a, b, t) for a, b, t in blocks] == [
        (1.0, 3.5, ["One two"]),
        (3.5, 5.5, ["Three"]),  # ended by the empty line, not the next words
        (19.5, 19.5 + sc.LAST_LINE, ["One two"]),
    ]


def test_srt_to_lrc_marks_gaps_and_drops_tags():
    assert sc.srt_to_lrc(SRT) == "[00:01.00]Hello there\n[00:03.00]Second\n[00:04.00]\n"
    later = SRT.replace("00:00:03,000 --> 00:00:04,000", "00:00:05,000 --> 00:00:06,000")
    assert "[00:02.50]\n[00:05.00]Second" in sc.srt_to_lrc(later)  # a real gap: words cleared


@pytest.mark.parametrize("fmt", ["srt", "vtt"])
def test_retime_blocks_shift_drop_and_renumber(fmt):
    text = (
        SRT
        if fmt == "srt"
        else "WEBVTT\n\n" + SRT.replace(",", ".").replace("1\n00", "00", 1).replace("2\n00", "00")
    )
    out = sc.retime(text, fmt, sc.Retime(-2.6, 1.0))
    times = [(a, b) for a, b, _ in sc._srt_blocks(out.replace(".", ","))] if fmt == "srt" else out
    if fmt == "srt":
        assert times == [(0.4, 1.4)] and out.startswith("1\n")  # the first ended before 0
    else:
        assert out.startswith("WEBVTT") and "00:00:00.400 --> 00:00:01.400" in out
        assert "Hello" not in out


def test_retime_ass_and_frame_rate():
    ass = "[Events]\nDialogue: 0,0:00:01.00,0:00:02.50,Default,,0,0,0,,Hi, there\n"
    out = sc.retime(ass, "ass", sc.Retime(0.0, sc.FRAME_RATE_FIXES["25_to_24"]))
    assert "0:00:01.04,0:00:02.60,Default,,0,0,0,,Hi, there" in out
    assert not sc.Retime().changes and sc.is_picture("hdmv_pgs_subtitle")


def test_marks_pair_up_and_run_to_the_end(tmp_path):
    (tmp_path / scenes.MARKS_FILE).write_text(
        "frame:1\nlavfi.black_start=2.0\nframe:9\nlavfi.black_end=3.5\nframe:20\nlavfi.black_start=9\n"
    )
    assert scenes.read_marks(str(tmp_path), 10.0) == [(2.0, 3.5), (9.0, 10.0)]
    assert "freezedetect" in " ".join(scenes.problem_cmd("x.mp4", "frozen", 1))


def test_edl_lines_up_with_the_source():
    text = scenes.edl([(0.0, 2.0), (2.0, 5.5)], 25, "clip.mp4", "clip", "Black")
    assert text.startswith("TITLE: clip\nFCM: NON-DROP FRAME")
    assert "002  AX       V     C        00:00:02:00 00:00:05:13 00:00:02:00 00:00:05:13" in text
    assert "* FROM CLIP NAME: clip.mp4" in text and "* COMMENT: Black 2" in text


def test_stereo_width_only_on_stereo():
    wide = dyn.Dynamics(width=1.8)
    assert dyn.dynamics_filter(wide) == "extrastereo=m=1.80"
    assert dyn.dynamics_filter(dyn.Dynamics(width=1.8, channels=1)) == "anull"
    assert dyn.dynamics_filter(dyn.Dynamics(width=1.0)) == "anull"


def test_kept_and_new_tags_are_written():
    keep = [
        mc.Finding("text", "title", "Holiday", tag=True),
        mc.Finding("device", "com.apple.quicktime.make", "Apple", tag=True),
        mc.Finding("chapters", "1 chapter title(s)", "x", "chapters"),  # not a tag: ignored
    ]
    args = mc._kept_tags([], keep, {"artist": " Me ", "album": ""})
    assert args == [
        "-metadata",
        "title=Holiday",
        "-metadata",
        "com.apple.quicktime.make=Apple",
        "-metadata",
        "artist=Me",
    ]
    left = [
        mc.Finding("text", "title", "Holiday", tag=True),
        mc.Finding("text", "artist", "X", tag=True),
    ]
    assert mc.leftovers(left, allowed=[("title", "Holiday")]) == left[1:]


@pytest.mark.skipif(os.name == "nt", reason="POSIX niceness")
def test_low_priority_only_for_queue_jobs():
    def nice_of(p: subprocess.Popen[bytes]) -> int:
        try:
            return os.getpriority(os.PRIO_PROCESS, p.pid)
        finally:
            proc.kill_tree(p)

    sleeper = [sys.executable, "-c", "import time; time.sleep(5)"]
    base = os.getpriority(os.PRIO_PROCESS, 0)
    proc.low_priority(True)
    try:
        assert nice_of(proc.spawn(sleeper)) == base  # not a queue job
        with proc.queue_job():
            assert nice_of(proc.spawn(sleeper)) == min(19, base + 10)
    finally:
        proc.low_priority(False)
    with proc.queue_job():
        assert nice_of(proc.spawn(sleeper)) == base
