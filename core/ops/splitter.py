"""
core/ops/splitter.py - one clip of the Multi-Splitter (gui/pages/cutting/splitter/).

Pure functions: values in, FFmpeg arguments out - no widgets, no window.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from core import encoders as enc
from core import ffmpeg as ff
from core.ops.chapters import parse_chapter_text


def clip_command(
    src: str, start: float, end: float, ext: str, *, keyframe: float | None = None
) -> tuple[list[str], float]:
    """(argv without its output, seconds) for [start, end] of *src*.

    With *keyframe* the clip is copied from that keyframe (at or before *start*,
    so it starts a little early but loses no quality); otherwise it is
    re-encoded and starts exactly."""
    begin = start if keyframe is None else keyframe
    cmd = [ff.ffmpeg_path(), "-y", "-ss", ff.ts(begin), "-i", src, "-t", ff.ts(end - begin)]
    cmd += ["-map", "0:v:0?", "-map", "0:a?"]
    if keyframe is not None:
        cmd += ["-c", "copy", "-sn", "-dn"]
    else:
        cmd += ["-sn", "-dn"]
        cmd += enc.video("h264", "very_high", hw="off", container="mp4").args
        cmd += enc.audio("aac", "192k", container="mp4")
    if ext.lower() in (".mp4", ".mov", ".m4v") and "-movflags" not in cmd:
        cmd += ["-movflags", "+faststart"]
    return cmd, end - begin


#: the most clips one split can make
MAX_CLIPS = 50


def equal_parts(total: float, parts: int) -> list[tuple[float, float]]:
    """*total* seconds in *parts* pieces of the same length."""
    parts = max(1, min(MAX_CLIPS, parts))
    step = total / parts
    return [(i * step, total if i == parts - 1 else (i + 1) * step) for i in range(parts)]


def every(total: float, seconds: float) -> list[tuple[float, float]]:
    """A piece every *seconds* (the last one shorter); at most MAX_CLIPS -
    raises ValueError when that would need more."""
    if seconds <= 0:
        raise ValueError("The length of each part must be more than 0 seconds.")
    count = -(-total // seconds)  # ceiling
    if count > MAX_CLIPS:
        raise ValueError(f"That would make {int(count)} clips - at most {MAX_CLIPS} at a time.")
    out: list[tuple[float, float]] = []
    t = 0.0
    while t < total - 0.01:
        out.append((t, min(total, t + seconds)))
        t += seconds
    return out


Cue = tuple[float, float, str]  # start, end, title


def cue_clips(marks: Sequence[tuple[float, str]], total: float) -> list[Cue]:
    """Clips from a list of start times with titles ("0:00 Intro", a chapter
    list): each runs to the next start, the last to *total*.  Times past the
    end are dropped; the same time twice counts once (its first title)."""
    starts: dict[float, str] = {}
    for at, title in sorted(marks, key=lambda m: m[0]):
        if 0 <= at < total - 0.04:
            starts.setdefault(round(at, 3), title.strip())
    times = sorted(starts)
    return [
        (a, times[i + 1] if i + 1 < len(times) else total, starts[a]) for i, a in enumerate(times)
    ]


def chapter_clips(chapters: Sequence[Mapping[str, Any]], total: float) -> list[Cue]:
    """A clip per chapter of a video (ffprobe's chapter list), named after its title."""
    out: list[Cue] = []
    for ch in chapters:
        try:
            a, b = float(ch.get("start_time", 0)), float(ch.get("end_time", total))
        except (TypeError, ValueError):
            continue
        b = min(b, total) if total > 0 else b
        if b - a > 0.04:
            tags: Mapping[str, Any] = ch.get("tags") or {}
            out.append((a, b, str(tags.get("title", "")).strip()))
    return out


def suffix_for(number: int, title: str) -> str:
    """A clip's file-name suffix from its title: "_03 Chorus" (just "_clip3"
    without one); characters no file name may hold are left out."""
    safe = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title)
    safe = re.sub(r"\s+", " ", safe).strip(" .")[:60]
    return f"_{number:02d} {safe}" if safe else f"_clip{number}"


_BARE_TIME = re.compile(r"^\s*((?:\d+:)?\d{1,2}:\d{2}(?:[.,]\d+)?)\s*$")


def cue_marks(text: str) -> list[tuple[float, str]]:
    """[(seconds, title)] from a pasted list: "0:00 Intro" / "12:30 - Part two"
    lines, bare times ("1:02:03.5", untitled), or subtitle cues."""
    marks = parse_chapter_text(text)
    for line in text.splitlines():
        m = _BARE_TIME.match(line)
        if m:
            marks.append((ff.parse_time(m.group(1).replace(",", ".")), ""))
    return marks
