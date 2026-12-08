"""
core/ops/chapters.py  -  Chapter lists: reading them from text, YouTube's rules,
and the timestamps they are written with (gui/pages/social/chapter_markers/).
"""

from __future__ import annotations

import re

from core import ffmpeg as ff


def fmt_yt(secs: float) -> str:
    """Format seconds as M:SS or H:MM:SS for YouTube."""
    secs = int(secs)
    h = secs // 3600
    m = (secs % 3600) // 60
    s = secs % 60
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def fmt_srt_tc(secs: float) -> str:
    """Format seconds as HH:MM:SS,000 for SRT."""
    h = int(secs) // 3600
    m = (int(secs) % 3600) // 60
    s = int(secs) % 60
    ms = min(999, round((secs - int(secs)) * 1000))
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


class Chapter:
    """A chapter: where it starts and its title."""

    def __init__(self, time_secs: float, title: str, auto: bool = False) -> None:
        self.time = time_secs
        self.title = title
        self.auto = auto  # auto-numbered: renumbered after every change


def parse_chapter_text(content: str) -> list[tuple[float, str]]:
    """[(seconds, title)] from SRT/VTT cues or 'H:MM:SS Title' / 'MM:SS - Title' lines."""
    out: list[tuple[float, str]] = []
    cue = re.compile(r"(\d+:\d{2}:\d{2}(?:[.,]\d{1,3})?)\s*-->.*\n(.+)")
    found = cue.findall(content)
    if found:
        for tc, title in found:
            out.append((_parse_tc(tc), re.sub(r"<[^>]+>", "", title).strip()))
        return out
    line_re = re.compile(r"^\s*\(?((?:\d+:)?\d{1,2}:\d{2}(?:[.,]\d+)?)\)?\s*[-–—:|]?\s*(.*)$")
    for line in content.splitlines():
        m = line_re.match(line)
        if m and m.group(2).strip():
            out.append((_parse_tc(m.group(1)), m.group(2).strip()))
    return out


def from_video(info: ff.MediaInfo) -> list[tuple[float, str]]:
    """[(seconds, title)] of the chapters a video already has, in order (a
    chapter without a title gets "", for the page to number)."""
    out: list[tuple[float, str]] = []
    for c in info.chapters:
        try:
            start = max(0.0, float(c.get("start_time", "")))
        except (TypeError, ValueError):
            continue
        title = str(ff.json_object(c.get("tags")).get("title") or "").strip()
        out.append((round(start, 3), title))
    return sorted(out, key=lambda x: x[0])


def _parse_tc(tc: str) -> float:
    return ff.parse_time(tc.replace(",", "."))


def youtube_issues(chapters: list[Chapter], duration: float) -> list[str]:
    """Why YouTube would reject these chapters (empty list = fine)."""
    issues: list[str] = []
    if len(chapters) < 3:
        issues.append(f"YouTube needs at least 3 chapters (you have {len(chapters)}).")
    if chapters and int(chapters[0].time) != 0:
        issues.append("The first chapter must start at 0:00.")
    secs = [int(c.time) for c in chapters]
    if len(set(secs)) != len(secs):
        issues.append("Two chapters share the same second.")
    for i, c in enumerate(chapters):
        end = chapters[i + 1].time if i + 1 < len(chapters) else (duration or c.time + 10)
        if end - c.time < 10:
            issues.append(f"'{c.title}' is shorter than 10 seconds.")
            break
    return issues


def _ends(chapters: list[Chapter], duration: float) -> list[float]:
    """Where each chapter ends: a millisecond before the next, the last at the
    video's end (or ten seconds on when that isn't known)."""
    return [
        chapters[i + 1].time - 0.001 if i + 1 < len(chapters) else duration or c.time + 10
        for i, c in enumerate(chapters)
    ]


def youtube_text(chapters: list[Chapter]) -> str:
    """The chapters as a YouTube description lists them ("0:00 Intro")."""
    return "\n".join(f"{fmt_yt(c.time)} {c.title}" for c in chapters)


def srt_text(chapters: list[Chapter], duration: float) -> str:
    """The chapters as subtitles (each shown for its whole length)."""
    lines: list[str] = []
    for i, (c, end) in enumerate(zip(chapters, _ends(chapters, duration), strict=True)):
        lines += [str(i + 1), f"{fmt_srt_tc(c.time)} --> {fmt_srt_tc(end)}", c.title, ""]
    return "\n".join(lines)


def _vtt_tc(s: float) -> str:
    h = int(s) // 3600
    m = (int(s) % 3600) // 60
    sec = int(s) % 60
    ms = int((s - int(s)) * 1000)
    return f"{h:02d}:{m:02d}:{sec:02d}.{ms:03d}"


def vtt_text(chapters: list[Chapter], duration: float) -> str:
    """The chapters as WebVTT cues."""
    lines = ["WEBVTT", ""]
    for c, end in zip(chapters, _ends(chapters, duration), strict=True):
        lines += [f"{_vtt_tc(c.time)} --> {_vtt_tc(end)}", c.title, ""]
    return "\n".join(lines)


def json_data(chapters: list[Chapter]) -> list[dict[str, object]]:
    return [{"time": c.time, "timestamp": fmt_yt(c.time), "title": c.title} for c in chapters]


def spans(chapters: list[Chapter], duration: float) -> list[tuple[float, float, str]]:
    """(start, end, title) of each chapter, for writing them into a video."""
    out: list[tuple[float, float, str]] = []
    for i, c in enumerate(chapters):
        end = chapters[i + 1].time if i + 1 < len(chapters) else duration
        out.append((c.time, max(end, c.time + 0.001), c.title))
    return out
