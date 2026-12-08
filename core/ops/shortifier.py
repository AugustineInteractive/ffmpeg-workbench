"""
core/ops/shortifier.py - command builders for gui/pages/social/shortifier.py (also used by core/cli/).

Pure functions: values in, FFmpeg arguments out - no widgets, no window.
"""

from __future__ import annotations

from typing import NamedTuple


class Platform(NamedTuple):
    """One row of PLATFORMS: name, width, height, longest video (s)."""

    name: str
    width: int
    height: int
    limit: int


# id: (name, width, height, max seconds or 0)
PLATFORMS = {
    "shorts": Platform("YouTube Shorts", 1080, 1920, 180),
    "shorts4k": Platform("YouTube Shorts 4K", 2160, 3840, 180),
    "tiktok": Platform("TikTok", 1080, 1920, 600),
    "reels": Platform("Instagram Reels", 1080, 1920, 180),
    "story": Platform("Instagram / Facebook Story", 1080, 1920, 60),
    "ig_square": Platform("Instagram post (square)", 1080, 1080, 60),
    "ig_portrait": Platform("Instagram post (portrait 4:5)", 1080, 1350, 60),
    "x": Platform("X / Twitter", 1920, 1080, 140),
    "youtube": Platform("YouTube (16:9)", 1920, 1080, 0),
    "youtube4k": Platform("YouTube 4K", 3840, 2160, 0),
    "linkedin": Platform("LinkedIn (square)", 1080, 1080, 600),
    "snapchat": Platform("Snapchat Spotlight", 1080, 1920, 60),
    "custom": Platform("Custom size", 0, 0, 0),
}


class Anchor(NamedTuple):
    """One row of ANCHORS: how it's named, x and y (0..1) of the part kept."""

    label: str
    x: float
    y: float


ANCHORS = {
    "center": Anchor("Centre", 0.5, 0.5),
    "top": Anchor("Top", 0.5, 0.0),
    "bottom": Anchor("Bottom", 0.5, 1.0),
    "left": Anchor("Left", 0.0, 0.5),
    "right": Anchor("Right", 1.0, 0.5),
}


def reframe_graph(
    tw: int, th: int, mode: str, anchor: str = "center", colour: str = "000000"
) -> str:
    """filter_complex from [0:v] to [v] at tw x th."""
    sq = "scale=iw*sar:ih,setsar=1"  # anamorphic sources -> square pixels first
    if mode == "crop":
        _l, ax, ay = ANCHORS.get(anchor, ANCHORS["center"])
        return (
            f"[0:v]{sq},scale={tw}:{th}:force_original_aspect_ratio=increase,"
            f"crop={tw}:{th}:x=(iw-ow)*{ax}:y=(ih-oh)*{ay},setsar=1,format=yuv420p[v]"
        )
    fit = f"scale={tw}:{th}:force_original_aspect_ratio=decrease:force_divisible_by=2"
    if mode in ("blur", "mirror"):
        bg = (
            f"scale={tw // 4}:{th // 4}:force_original_aspect_ratio=increase,crop={tw // 4}:{th // 4},"
            + ("hflip,vflip," if mode == "mirror" else "")
            + f"gblur=sigma={12 if mode == 'blur' else 2},eq=brightness=-0.06,scale={tw}:{th},setsar=1"
        )
        return (
            f"[0:v]{sq},split[a][b];[a]{bg}[bg];[b]{fit},setsar=1[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p[v]"
        )
    col = {"black": "black", "white": "white"}.get(mode, f"0x{colour}")
    return (
        f"[0:v]{sq},{fit},pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:color={col},setsar=1,format=yuv420p[v]"
    )


#: the most a video is sped up to fit a platform's limit (more looks silly)
MAX_SPEED_UP = 4.0


def fit_speed(duration: float, limit: float) -> float:
    """How much faster *duration* seconds must play to fit *limit* (1: it fits);
    at most MAX_SPEED_UP - the rest is then trimmed."""
    if limit <= 0 or duration <= limit:
        return 1.0
    return min(MAX_SPEED_UP, duration / limit * 1.002)


def faster(graph: str, factor: float) -> str:
    """Reframe *graph* (from [0:v]) playing *factor* times as fast."""
    if abs(factor - 1.0) < 1e-6:
        return graph
    return graph.replace("[0:v]", f"[0:v]setpts=PTS/{factor:.5f},", 1)


def faster_audio(factor: float) -> str:
    """atempo for *factor* (each atempo step takes at most 2x for clean sound)."""
    steps: list[str] = []
    left = factor
    while left > 2.0:
        steps.append("atempo=2.0")
        left /= 2.0
    steps.append(f"atempo={left:.5f}")
    return ",".join(steps)


def faster_audio_args(factor: float, container: str) -> list[str]:
    """The first sound track played *factor* times as fast, encoded for *container*."""
    from core import encoders as enc

    return ["-map", "0:a:0", "-af", faster_audio(factor), *enc.default_audio(container)]


class LengthPlan(NamedTuple):
    """How a video becomes the right length: *speed* it plays at, where the
    output stops (*cut_at*, None: at its end) and how long the result is."""

    speed: float
    cut_at: float | None
    duration: float


def plan_length(duration: float, limit: float, how: str, start: float = 0.0) -> LengthPlan:
    """The plan for a *duration* s video started *start* s in, for a platform
    allowing *limit* s (0: no limit).  *how* is "trim", "speed" or "keep"."""
    left = max(0.0, duration - max(0.0, start))
    if how == "keep" or limit <= 0 or left <= limit:
        return LengthPlan(1.0, None, left)
    speed = fit_speed(left, limit) if how == "speed" else 1.0
    if left / speed > limit:
        return LengthPlan(speed, float(limit), float(limit))
    return LengthPlan(speed, None, left / speed)


def start_args(start: float) -> list[str]:
    """Input options that begin the video *start* s in (none at the start)."""
    return ["-ss", f"{start:.3f}"] if start > 0 else []
