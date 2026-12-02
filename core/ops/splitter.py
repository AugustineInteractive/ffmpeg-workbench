"""
core/ops/splitter.py - one clip of the Multi-Splitter (tabs/cutting/splitter.py).

Pure functions: values in, FFmpeg arguments out - no widgets, no Tk.
"""

from __future__ import annotations

from core import encoders as enc
from core import ffmpeg as ff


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
