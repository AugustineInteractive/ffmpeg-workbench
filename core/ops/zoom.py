"""
core/ops/zoom.py - Animated Zoom (gui/pages/visuals/zoom.py): punch-ins, pulses, Ken
Burns moves and keyframed pans as expressions of time, drawn with zoompan (or
libplacebo on the GPU).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def _progress(a: float, b: float) -> str:
    return f"clip((T-{a:.3f})/{max(b - a, 0.001):.3f},0,1)"


def _ease(p: str, kind: str) -> str:
    if kind == "linear":
        return p
    if kind == "snappy":
        return f"(1-pow(1-{p},3))"
    return f"({p}*{p}*(3-2*{p}))"


def zoom_exprs(mode: str, p: Mapping[str, Any], duration: float) -> tuple[str, str, str]:
    """(zoom, focus_x, focus_y) expressions in T (seconds); focus as 0..1 of the frame."""
    ease = p.get("ease", "smooth")
    if mode == "punch":
        ramp = 0.18 if ease == "snappy" else 0.5
        a, b = p["start"], max(p["end"], p["start"] + 2 * ramp)
        e = f"({_ease(_progress(a, a + ramp), ease)}-{_ease(_progress(b - ramp, b), ease)})"
        return f"1+{p['zoom'] - 1:.4f}*{e}", f"{p['x'] / 100:.4f}", f"{p['y'] / 100:.4f}"
    if mode == "pulse":
        e = f"sin(PI*{_progress(p['time'], p['time'] + p['dur'])})"
        return f"1+{p['zoom'] - 1:.4f}*{e}", f"{p['x'] / 100:.4f}", f"{p['y'] / 100:.4f}"
    if mode == "kenburns":
        e = _ease(_progress(0, duration), ease)
        z = p["zoom"]
        d = p["dir"]
        if d == "in":
            return f"1+{z - 1:.4f}*{e}", "0.5", "0.5"
        if d == "out":
            return f"{z:.4f}-{z - 1:.4f}*{e}", "0.5", "0.5"
        if d in ("lr", "rl"):
            return f"{z:.4f}", (f"({e})" if d == "lr" else f"(1-{e})"), "0.5"
        return f"{z:.4f}", "0.5", (f"({e})" if d == "tb" else f"(1-{e})")
    # keyframes
    e = _ease(_progress(p["t0"], p["t1"]), ease)
    (x0, y0, z0), (x1, y1, z1) = p["from"], p["to"]
    return (
        f"{z0:.4f}+{z1 - z0:.4f}*{e}",
        f"{x0 / 100:.4f}+{(x1 - x0) / 100:.4f}*{e}",
        f"{y0 / 100:.4f}+{(y1 - y0) / 100:.4f}*{e}",
    )


#: the most a handheld shake moves the picture, as a share of the frame (at amount 10)
SHAKE_MAX = 0.04


def _wobble(freqs: tuple[float, float, float], phases: tuple[float, float, float]) -> str:
    """A smooth, never-repeating wander between -1 and 1 in T (three sines whose
    rates don't line up, like a hand's tremor, sway and drift)."""
    weights = (1.0, 0.6, 0.3)
    terms = "+".join(
        f"{w}*sin(2*PI*{f}*T+{p})" for w, f, p in zip(weights, freqs, phases, strict=True)
    )
    return f"(({terms})/{sum(weights)})"


def with_shake(exprs: tuple[str, str, str], amount: float) -> tuple[str, str, str]:
    """*exprs* (zoom, focus x, focus y) with a handheld camera's wobble on top:
    *amount* 0 (none) to 10 moves the point in view by up to :data:`SHAKE_MAX` of
    the frame, zoomed in just enough that the wobble never shows an edge."""
    a = max(0.0, min(10.0, amount)) / 10 * SHAKE_MAX
    if a < 1e-4:
        return exprs
    z, fx, fy = exprs
    room = 1 / (1 - 2 * a)
    dx = _wobble((0.83, 2.17, 5.3), (0.0, 1.3, 0.7))
    dy = _wobble((0.71, 1.93, 4.7), (2.1, 0.4, 2.9))
    return f"({z})*{room:.4f}", f"({fx})+{a:.4f}*{dx}", f"({fy})+{a:.4f}*{dy}"


def zoom_filter(
    exprs: tuple[str, str, str],
    size: tuple[int, int],
    fps: str,
    *,
    gpu: bool,
    pix_fmt: str = "yuv420p",
    supersample: bool = True,
) -> str:
    z, fx, fy = exprs
    w, h = size
    if gpu:
        z, fx, fy = (e.replace("T", "t") for e in (z, fx, fy))
        return (
            f"libplacebo=w={w}:h={h}:crop_w='iw/max(1,{z})':crop_h='ih/max(1,{z})':"
            f"crop_x='clip(({fx})*iw-crop_w/2,0,iw-crop_w)':crop_y='clip(({fy})*ih-crop_h/2,0,ih-crop_h)':"
            f"format={pix_fmt}"
        )
    z, fx, fy = (e.replace("T", "it") for e in (z, fx, fy))
    pre = "scale=iw*2:ih*2:flags=bicubic," if supersample else ""
    return (
        f"{pre}zoompan=z='max(1,{z})':x='clip(({fx})*iw-iw/zoom/2,0,iw-iw/zoom)':"
        f"y='clip(({fy})*ih-ih/zoom/2,0,ih-ih/zoom)':d=1:s={w}x{h}:fps={fps},setsar=1"
    )
