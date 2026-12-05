"""
core/media_check.py  -  Is a media file damaged?

The Media Inspector's "Check for damage": the whole file is decoded (nothing is
written) and every error FFmpeg reports on the way is collected - broken
blocks of picture, undecodable sound packets, a file that ends too soon - with
roughly where in the file it happened.  ``notes()`` turns the result into the
Inspector's ``(level, message)`` notes (core/media_notes.py).
"""

from __future__ import annotations

import re
import threading
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from core import ffmpeg as ff
from core.i18n import t

#: problems kept with their text (the count goes on past this)
KEEP = 500
#: "[h264 @ 0x55...]" - the decoder (or demuxer) that complained; "dec:" in newer logs
_SOURCE = re.compile(r"\[(?:dec:)?([A-Za-z0-9_-]+) @ 0x[0-9a-fA-F]+\]")
#: the "[...]" prefixes in front of the message itself
_PREFIXES = re.compile(r"^(?:\s*\[[^\]]*\])+\s*")


@dataclass(frozen=True, slots=True)
class Problem:
    at: float  # seconds into the file, about
    source: str  # the codec or format that reported it ("h264", "aac", "mpegts"), or ""
    message: str


@dataclass(frozen=True, slots=True)
class CheckReport:
    problems: tuple[Problem, ...]  # the first KEEP of them
    count: int  # all of them
    completed: bool  # the decode reached the end (False: stopped, or FFmpeg gave up)
    cancelled: bool = False


def check_command(path: str) -> list[str]:
    """Decode every stream of *path* to nowhere, logging only errors."""
    return [
        *(ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-v", "error"),
        *("-i", path, "-map", "0:v?", "-map", "0:a?", "-f", "null", "-"),
    ]


def parse_line(line: str) -> tuple[str, str] | None:
    """(source, message) of an error line FFmpeg wrote, or None for a blank one."""
    text = line.strip()
    if not text:
        return None
    sources = _SOURCE.findall(text)
    message = _PREFIXES.sub("", text).strip()
    return (sources[-1] if sources else ""), message or text


class _Collector:
    """Gathers error lines with the time the decode had reached when each came."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.at = 0.0
        self.problems: list[Problem] = []
        self.count = 0

    def line(self, text: str) -> None:
        parsed = parse_line(text)
        if parsed is None:
            return
        with self.lock:
            self.count += 1
            if len(self.problems) < KEEP:
                self.problems.append(Problem(self.at, *parsed))


def check(
    path: str,
    duration: float,
    *,
    cancel: Callable[[], bool] | None = None,
    on_progress: Callable[[float], object] | None = None,
) -> CheckReport:
    """Decode all of *path* (*duration* seconds long) and report what went wrong.
    *on_progress(fraction)* is called from this thread as the decode goes on."""
    found = _Collector()

    def progress(p: ff.Progress) -> None:
        with found.lock:
            found.at = p.out_time
        if on_progress is not None and p.fraction is not None:
            on_progress(p.fraction)

    res = ff.run(
        check_command(path),
        duration=duration or None,
        on_line=found.line,
        on_progress=progress,
        cancel=cancel,
    )
    return CheckReport(
        problems=tuple(found.problems),
        count=found.count,
        completed=res.returncode == 0 and not res.cancelled,
        cancelled=res.cancelled,
    )


def where(source: str, info: ff.MediaInfo) -> str:
    """ "picture", "sound" or "file" - which part of *info* a *source* belongs to."""
    for s in info.streams:
        if s.codec and s.codec == source:
            return {"video": "picture", "audio": "sound"}.get(s.type, "file")
    return "file"


def notes(report: CheckReport, info: ff.MediaInfo) -> list[tuple[str, str]]:
    """The Inspector's notes for *report*: one line saying how it went, then the
    commonest kinds of error."""
    if report.cancelled:
        return [("info", t("inspector.check_stopped"))]
    if not report.count:
        if report.completed:
            return [("ok", t("inspector.check_clean"))]
        return [("warn", t("inspector.check_gave_up"))]
    parts = Counter(where(p.source, info) for p in report.problems)
    first = report.problems[0].at if report.problems else 0.0
    out = [
        (
            "warn",
            t(
                "inspector.check_found",
                count=report.count,
                picture=parts["picture"],
                sound=parts["sound"],
                other=parts["file"],
                at=ff.format_time(first),
            ),
        )
    ]
    if not report.completed:
        out.append(("warn", t("inspector.check_gave_up")))
    kinds = Counter(_kind(p.message) for p in report.problems)
    example = {_kind(p.message): p for p in reversed(report.problems)}  # each kind's first
    for kind, n in kinds.most_common(4):
        p = example[kind]
        out.append(("info", f"{n}× {p.source + ': ' if p.source else ''}{p.message}"))
    return out


def _kind(message: str) -> str:
    """*message* with its numbers left out, so errors of one kind count together."""
    return re.sub(r"\d+", "#", message)
