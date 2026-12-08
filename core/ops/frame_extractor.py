"""
core/ops/frame_extractor.py - command builders for gui/pages/social/frame_extractor.py (also used by core/cli/).

Pure functions: values in, FFmpeg arguments out - no widgets, no window.
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence
from dataclasses import dataclass

from core import ffmpeg as ff
from core.ops import scenes
from core.queue_manager import TaskContext


def quality_args(ext: str, quality: int) -> list[str]:
    q = max(1, min(100, int(quality)))
    if ext == "jpg":
        return ["-c:v", "mjpeg", "-q:v", str(max(2, min(31, round(31 - (q - 1) * 29 / 99))))]
    if ext == "webp":
        return ["-c:v", "libwebp", "-quality", str(q), "-lossless", "0"]
    if ext == "tiff":
        return ["-c:v", "tiff", "-compression_algo", "deflate"]
    return ["-c:v", "png"]


def times_select(times: Sequence[float], fps: float) -> str:
    """select= expression picking the frame nearest to each time."""
    half = 0.5 / max(fps, 1.0)
    return "+".join(f"between(t,{tm - half:.4f},{tm + half - 1e-4:.4f})" for tm in times)


def single_cmd(src: str, at: float, out: str, quality: Sequence[str]) -> list[str]:
    """The frame at *at* as one picture."""
    head = [ff.ffmpeg_path(), "-y", "-ss", ff.ts(at), "-i", src, "-frames:v", "1", "-an"]
    return [*head, *quality, "-update", "1", out]


def interval_cmd(
    src: str,
    part: tuple[float, float],
    every: float,
    fps: float,
    pattern: str,
    quality: Sequence[str],
) -> list[str]:
    """One frame every *every* seconds of *part*, numbered into *pattern* (an image2 pattern)."""
    start, end = part
    pick = f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{every - 0.5 / fps:.4f})'"
    head = [ff.ffmpeg_path(), "-y", "-ss", ff.ts(start), "-to", ff.ts(end), "-i", src, "-an"]
    return [*head, "-vf", pick, "-fps_mode", "passthrough", *quality, pattern]


#: how far either side of the chosen moment "the sharpest frame nearby" looks (s)
SHARP_WINDOW = 0.5
BLUR_FILE = "blur.txt"


def sharpness_cmd(src: str, start: float, length: float) -> list[str]:
    """Measure how blurred each frame of *length* s from *start* is (on a small
    copy); run it in a folder: the numbers go to BLUR_FILE there."""
    look = "scale=640:-2,blurdetect=block_width=32:block_height=32"
    look += f",metadata=print:key=lavfi.blur:file={BLUR_FILE}"
    head = [ff.ffmpeg_path(), "-ss", ff.ts(start), "-t", ff.ts(length), "-i", src]
    return [*head, "-an", "-sn", "-dn", "-vf", look, "-fps_mode", "passthrough", "-f", "null", "-"]


_BLUR = re.compile(r"pts_time:\s*(-?[\d.]+)\s*\n\s*lavfi\.blur=([\d.]+)")


def sharpest_time(measured: str, start: float, near: float) -> float | None:
    """The time of the least blurred frame in what sharpness_cmd wrote (its
    times counted from *start*); of equally sharp ones, the nearest to *near*.
    None when nothing was measured."""
    ranked = [
        (round(float(b), 3), abs(start + float(t) - near), start + float(t))
        for t, b in _BLUR.findall(measured)
    ]
    return min(ranked)[2] if ranked else None


def sharp_window(at: float, duration: float) -> tuple[float, float]:
    """(start, length) of the stretch around *at* searched for its sharpest frame."""
    start = max(0.0, at - SHARP_WINDOW)
    end = min(duration, at + SHARP_WINDOW) if duration > 0 else at + SHARP_WINDOW
    return start, max(0.05, end - start)


@dataclass(frozen=True, slots=True, kw_only=True)
class SharpestFrame:
    """The queued job: the least blurred frame within SHARP_WINDOW of *at*, as one picture."""

    src: str
    at: float
    duration: float
    out: str
    quality: tuple[str, ...]

    def run(self, _p: object, _c: object, ctx: TaskContext) -> int:
        tmp = ctx.tempdir()
        start, length = sharp_window(self.at, self.duration)
        ctx.span(0.0, 0.8).run(sharpness_cmd(self.src, start, length), duration=length, cwd=tmp)
        try:
            with open(os.path.join(tmp, BLUR_FILE), encoding="utf-8", errors="replace") as fh:
                best = sharpest_time(fh.read(), start, self.at)
        except OSError:
            best = None
        at = self.at if best is None else best
        ctx.log(f"Sharpest frame: {ff.format_time(at)} (asked for {ff.format_time(self.at)})")
        ctx.span(0.8, 1.0).run(single_cmd(self.src, at, ctx.output(self.out), self.quality))
        return 0


@dataclass(frozen=True, slots=True, kw_only=True)
class SceneFrames:
    """The queued job: find the shot changes, then save the first frame of each
    scene (at least *min_len* seconds apart) into *pattern*."""

    src: str
    threshold: float
    min_len: float
    fps: float
    duration: float
    pattern: str
    quality: tuple[str, ...]

    def run(self, _p: object, _c: object, ctx: TaskContext) -> int:
        starts = scenes.detect(
            ctx.span(0.0, 0.7), self.src, self.threshold, self.min_len, self.duration
        )
        more = " …" if len(starts) > 20 else ""
        ctx.log(
            f"{len(starts)} scene(s): " + ", ".join(ff.format_time(s) for s in starts[:20]) + more
        )
        pick = f"select='{times_select(starts, self.fps)}'"
        save = [
            ff.ffmpeg_path(),
            "-y",
            "-i",
            self.src,
            "-an",
            "-sn",
            "-vf",
            pick,
            "-fps_mode",
            "passthrough",
        ]
        ctx.span(0.7, 1.0).run([*save, *self.quality, self.pattern], duration=self.duration)
        return 0
