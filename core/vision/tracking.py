"""
core/vision/tracking.py - following something through a video: draw a box
around it on one frame, and get where that box is on every frame after.

Two trackers from OpenCV:

* ``vit`` - VitTrack, a small neural network: copes with turns, blur and
  things passing in front (the default);
* ``csrt`` - the classic CSRT: no model, steady on things that keep their look.

The path comes back as :class:`Spot` (seconds, box centre and size, all as
shares of the frame, and how sure the tracker was), steadied, and can be
thinned to keyframes (core/keyframes.py) for tools that move things.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from core import packs
from core.vision import cv2, frames

TRACKERS = ("vit", "csrt")
WORK_SIDE = 640  # frames are followed at this size (long side): fast, and plenty


@dataclass(frozen=True)
class Spot:
    t: float
    x: float  # centre, 0..1 of the width
    y: float  # centre, 0..1 of the height
    w: float  # 0..1 of the width
    h: float  # 0..1 of the height
    sure: float = 1.0  # 0..1; low when the tracker lost it


def _tracker(kind: str) -> Any:
    cv = cv2()
    if kind == "vit":
        params = cv.TrackerVit_Params()
        params.net = packs.model("object_tracking_vittrack_2023sep.onnx")
        return cv.TrackerVit.create(params)
    if kind == "csrt":
        return cv.TrackerCSRT.create()
    raise ValueError(f"unknown tracker {kind!r}")


def follow(
    src: str,
    start: float,
    box: tuple[float, float, float, float],
    *,
    end: float = 0.0,
    kind: str = "vit",
    progress: Callable[[float], object] = lambda _f: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> list[Spot]:
    """Follow *box* (x, y, w, h as shares of the frame, at *start* seconds)
    until *end* (0 = the end of the video)."""
    clip = frames.open_clip(
        src, start=start, length=max(0.0, end - start) if end > start else 0.0, max_side=WORK_SIDE
    )
    w, h = clip.width, clip.height
    tracker = _tracker(kind)
    spots: list[Spot] = []
    total = clip.frames
    for i, image in enumerate(frames.frames(clip, cancelled=cancelled)):
        t = start + i / clip.fps
        if i == 0:
            rect = (
                round(box[0] * w),
                round(box[1] * h),
                max(4, round(box[2] * w)),
                max(4, round(box[3] * h)),
            )
            tracker.init(image, rect)
            spots.append(Spot(t, box[0] + box[2] / 2, box[1] + box[3] / 2, box[2], box[3]))
            continue
        ok, rect = tracker.update(image)
        sure = float(tracker.getTrackingScore()) if kind == "vit" else (1.0 if ok else 0.0)
        if ok and rect[2] > 0 and rect[3] > 0:
            x, y, bw, bh = (float(v) for v in rect)
            spots.append(Spot(t, (x + bw / 2) / w, (y + bh / 2) / h, bw / w, bh / h, sure))
        else:  # lost: stay where it was last seen
            spots.append(replace(spots[-1], t=t, sure=0.0))
        if i % 10 == 0:
            progress(min(1.0, i / total))
    progress(1.0)
    return steady(spots)


def steady(spots: list[Spot], seconds: float = 0.15) -> list[Spot]:
    """Smooth the jitter out of a path (a moving average over *seconds*),
    keeping its timing."""
    if len(spots) < 3:
        return spots
    span = max(1, round(seconds / max(1e-3, (spots[-1].t - spots[0].t) / (len(spots) - 1)) / 2))
    out: list[Spot] = []
    for i, s in enumerate(spots):
        near = spots[max(0, i - span) : i + span + 1]
        n = len(near)
        out.append(
            Spot(
                s.t,
                sum(p.x for p in near) / n,
                sum(p.y for p in near) / n,
                sum(p.w for p in near) / n,
                sum(p.h for p in near) / n,
                s.sure,
            )
        )
    return out


def thin(spots: list[Spot], tolerance: float = 0.004) -> list[Spot]:
    """The fewest spots that keep the path within *tolerance* (a share of the
    frame) when joined by straight lines - keyframes for an FFmpeg expression
    (Ramer-Douglas-Peucker on position and size)."""
    if len(spots) <= 2:
        return list(spots)

    def off(p: Spot, a: Spot, b: Spot) -> float:
        k = 0.0 if b.t == a.t else (p.t - a.t) / (b.t - a.t)
        return max(
            abs(p.x - (a.x + k * (b.x - a.x))),
            abs(p.y - (a.y + k * (b.y - a.y))),
            abs(p.w - (a.w + k * (b.w - a.w))),
            abs(p.h - (a.h + k * (b.h - a.h))),
        )

    keep = {0, len(spots) - 1}
    stack = [(0, len(spots) - 1)]
    while stack:
        i, j = stack.pop()
        worst, at = 0.0, -1
        for k in range(i + 1, j):
            d = off(spots[k], spots[i], spots[j])
            if d > worst:
                worst, at = d, k
        if worst > tolerance and at > 0:
            keep.add(at)
            stack += [(i, at), (at, j)]
    return [spots[k] for k in sorted(keep)]


def expression(spots: list[Spot], field: str, scale: str) -> str:
    """An FFmpeg expression of time ``t`` following *field* ("x", "y", "w",
    "h") of the path, times *scale* (e.g. "W"), straight between spots."""
    pts = [(s.t, getattr(s, field)) for s in spots]
    if not pts:
        return "0"
    expr = f"{pts[-1][1]:.5f}"
    for (t0, v0), (t1, v1) in reversed(list(itertools.pairwise(pts))):
        if math.isclose(t1, t0):
            continue
        slope = (v1 - v0) / (t1 - t0)
        expr = f"if(lt(t,{t1:.3f}),{v0:.5f}+{slope:.6f}*(t-{t0:.3f}),{expr})"
    return f"({scale})*(if(lt(t,{pts[0][0]:.3f}),{pts[0][1]:.5f},{expr}))"
