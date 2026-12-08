"""
core/ops/text_watermark.py - the text watermark for gui/pages/social/watermark.py.

Pure functions: values in, a libass subtitle script out (core/ass.py) - no
widgets, no window code.  Places, time ranges, the bouncing (DVD style) path and the
jumping spots.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

from core import ass
from core import ffmpeg as ff
from core import keyframes as kf

Segment = tuple[float, float, float, float, float, float]  # t0, t1, x0, y0, x1, y1

PLACES = {
    "tl": "Top left",
    "tc": "Top centre",
    "tr": "Top right",
    "ml": "Middle left",
    "center": "Centre",
    "mr": "Middle right",
    "bl": "Bottom left",
    "bc": "Bottom centre",
    "br": "Bottom right",
    "custom": "Custom spot (%)",
    "bounce": "Bouncing (DVD style)",
    "jump": "Jumping around",
    "tile": "Tiled across the picture",
}

#: the most copies a tiled mark draws (a tiny mark on a big video stops here)
MAX_TILES = 240


class _Anchor(NamedTuple):
    """One row of _ANCHOR: ASS alignment, x and y (0..1)."""

    alignment: int
    x: float
    y: float


_ANCHOR = {
    "tl": _Anchor(7, 0, 0),
    "tc": _Anchor(8, 0.5, 0),
    "tr": _Anchor(9, 1, 0),
    "ml": _Anchor(4, 0, 0.5),
    "center": _Anchor(5, 0.5, 0.5),
    "mr": _Anchor(6, 1, 0.5),
    "bl": _Anchor(1, 0, 1),
    "bc": _Anchor(2, 0.5, 1),
    "br": _Anchor(3, 1, 1),
}


def parse_ranges(text: str) -> list[tuple[float, float]]:
    """'0-5, 20-25.5, 1:00-1:10' -> [(0, 5), (20, 25.5), (60, 70)]."""
    out: list[tuple[float, float]] = []
    for part in (text or "").replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        a, sep, b = part.partition("-")
        if not sep:
            raise ValueError(f"'{part}' is not a range like 5-10.")
        start, end = ff.parse_time(a.strip()), ff.parse_time(b.strip())
        if end <= start:
            raise ValueError(f"In '{part}' the end must be after the start.")
        out.append((start, end))
    return sorted(out)


def anchor_xy(key: str, w: float, h: float, margin: float) -> tuple[int, float, float]:
    an, fx, fy = _ANCHOR[key]
    x = margin + (w - 2 * margin) * fx
    y = margin + (h - 2 * margin) * fy
    return an, x, y


def bounce_path(
    duration: float, w: float, h: float, tw: float, th: float, speed: float, seed: int = 3
) -> list[Segment]:
    """[(t0, t1, x0, y0, x1, y1)] straight segments of a box bouncing off the edges (top-left coords)."""
    rng = random.Random(seed)
    tw, th = min(tw, w * 0.9), min(th, h * 0.9)
    x, y = rng.uniform(0, max(w - tw, 1)), rng.uniform(0, max(h - th, 1))
    vx, vy = speed * 0.8, speed * 0.6
    tm = 0.0
    segs: list[Segment] = []
    while tm < duration and len(segs) < 5000:
        tx = ((w - tw - x) / vx if vx > 0 else -x / vx) if vx else float("inf")
        ty = ((h - th - y) / vy if vy > 0 else -y / vy) if vy else float("inf")
        dt = max(min(tx, ty, duration - tm), 0.001)
        nx, ny = x + vx * dt, y + vy * dt
        segs.append((tm, tm + dt, x, y, nx, ny))
        x, y, tm = nx, ny, tm + dt
        if abs(dt - tx) < 1e-6:
            vx = -vx
        if abs(dt - ty) < 1e-6:
            vy = -vy
    return segs


@dataclass(frozen=True, slots=True, kw_only=True)
class TextMark:
    """A text watermark: what it says, how it looks and where it goes.

    *place*: a key of PLACES (*custom* is an x/y % spot; "jump" moves every
    *every* seconds, or a random time in *random_every*; "bounce" moves at
    *speed* px/s at 1080p).  *ranges*: when it shows ((start, end) seconds;
    None = always), with soft fades when *fade*."""

    text: str
    place: str = "br"
    font: str = "Montserrat"
    size: int = 64
    colour: str = "#FFFFFF"
    opacity: float = 1.0
    bold: bool = True
    italic: bool = False
    shadow: bool = True
    outline: bool = True
    angle: float = 0.0
    custom: tuple[float, float] = (50.0, 50.0)
    every: float = 3.0
    random_every: tuple[float, float] | None = None
    ranges: Sequence[tuple[float, float]] | None = None
    fade: bool = True
    speed: float = 180.0
    seed: int = 7
    keys: Sequence[kf.Key] = ()  # when given, it moves by these keyframes instead
    ease: str = "smooth"


def centre_of(place: str, custom: tuple[float, float]) -> tuple[float, float]:
    """Roughly where a mark at *place* sits, as % of the picture (a first keyframe)."""
    if place == "custom":
        return custom
    _an, fx, fy = _ANCHOR.get(place, _ANCHOR["center"])
    return 12 + 76 * fx, 7 + 86 * fy


Placement = tuple[float, float, str]  # (from, to, ASS position/motion tags)


def _jumps(
    mark: TextMark, w: int, h: int, duration: float, margin: float, rot: str
) -> list[Placement]:
    """A corner or edge chosen at random every few seconds, never the same twice running."""
    rng = random.Random(mark.seed)
    spots = [k for k in _ANCHOR if k != "center"]
    out: list[Placement] = []
    tm, last = 0.0, None
    while tm < duration:
        step = rng.uniform(*mark.random_every) if mark.random_every else mark.every
        key = rng.choice([k for k in spots if k != last])
        last = key
        an, x, y = anchor_xy(key, w, h, margin)
        out.append((tm, min(tm + step, duration), f"\\an{an}\\pos({x:.0f},{y:.0f}){rot}"))
        tm += step
    return out


def tile_spots(w: float, h: float, tw: float, th: float) -> list[tuple[float, float]]:
    """Centres of copies of a *tw* x *th* mark repeated over a *w* x *h* picture:
    rows three text-heights apart, a text-width and a half between copies, every
    other row shifted half a step (like bricks), running past the edges so a
    turned pattern still reaches the corners; at most MAX_TILES of them."""
    step_x = max(tw * 1.5, w / 16, 24.0)
    step_y = max(th * 3, h / 12, 24.0)
    while (w / step_x + 3) * (h / step_y + 3) > MAX_TILES:
        step_x, step_y = step_x * 1.15, step_y * 1.15
    spots: list[tuple[float, float]] = []
    row, y = 0, -step_y
    while y <= h + step_y:
        x = -step_x + (step_x / 2 if row % 2 else 0)
        while x <= w + step_x:
            spots.append((x, y))
            x += step_x
        row, y = row + 1, y + step_y
    return spots


def _placements(
    mark: TextMark, w: int, h: int, duration: float, text_size: tuple[float, float]
) -> list[Placement]:
    """Where the mark is, when: bouncing, jumping about, at a custom spot or an anchor."""
    u = min(w, h) / 1080
    margin = 30 * u
    rot = f"\\frz{-mark.angle:g}" if mark.angle else ""
    if mark.place == "bounce":
        path = bounce_path(duration, w, h, *text_size, mark.speed * u, mark.seed)
        return [
            (a, b, f"\\an7\\move({x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f})")
            for a, b, x0, y0, x1, y1 in path
        ]
    if mark.place == "jump":
        return _jumps(mark, w, h, duration, margin, rot)
    if mark.place == "tile":
        return [
            (0, duration, f"\\an5\\pos({x:.0f},{y:.0f}){rot}")
            for x, y in tile_spots(w, h, *text_size)
        ]
    if mark.place == "custom":
        x, y = w * mark.custom[0] / 100, h * mark.custom[1] / 100
        return [(0, duration, f"\\an5\\pos({x:.0f},{y:.0f}){rot}")]
    an, x, y = anchor_xy(mark.place, w, h, margin)
    return [(0, duration, f"\\an{an}\\pos({x:.0f},{y:.0f}){rot}")]


def build_script(mark: TextMark, w: int, h: int, duration: float) -> ass.Script:
    """The watermark as a subtitle script for a *w* x *h* video of *duration* s."""
    sc = ass.Script(w, h)
    u = min(w, h) / 1080
    px = max(8, round(mark.size * u))
    sc.style(
        ass.Style(
            "WM",
            font=mark.font,
            size=px,
            colour=mark.colour,
            bold=mark.bold,
            italic=mark.italic,
            outline=(2.5 * u if mark.outline else 0),
            shadow=(2 * u if mark.shadow else 0),
            back_alpha=0.5,
        )
    )
    body = ass.escape(mark.text)
    alpha = f"\\alpha{ass.alpha_tag(1 - mark.opacity)}"
    windows = mark.ranges or [(0.0, duration)]
    fade_tag = "\\fad(300,300)" if mark.fade else ""
    if mark.keys:  # moving by keyframes: libass's \move and \t between them
        kf.ass_events(
            mark.keys,
            (w, h),
            body,
            duration,
            lambda a, b, txt: sc.add(a, b, txt, "WM"),
            mark.ease,
        )
        return sc
    text_size = ass.text_width(mark.text, px, bold=mark.bold), px * 1.2
    for a, b, tags in _placements(mark, w, h, duration, text_size):
        for ra, rb in windows:  # shown only inside the chosen time ranges
            s, e = max(a, ra), min(b, rb)
            if e - s > 0.04:
                fades = fade_tag if (s == ra or e == rb) and mark.fade else ""
                sc.add(s, e, f"{{{tags}{alpha}{fades}}}{body}", "WM")
    return sc
