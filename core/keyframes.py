"""
core/keyframes.py - moving an overlay over time: keyframes (where it is, how
big, turned how far, how see-through) and the FFmpeg expressions and filters
that move it smoothly from one to the next.

Used by Image Watermark, Picture-in-Picture (overlays drawn by FFmpeg) and the
text Watermarker (drawn by libass - :func:`ass_events`).  A position is the
overlay's centre as % of the picture, so keyframes fit any video size.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

EASES = ("linear", "smooth")


@dataclass(frozen=True, slots=True)
class Key:
    """At *t* seconds: centre at (*x*, *y*) % of the picture, *scale* % of the
    overlay's own size, turned *angle* degrees clockwise, *opacity* 0..1."""

    t: float
    x: float = 50.0
    y: float = 50.0
    scale: float = 100.0
    angle: float = 0.0
    opacity: float = 1.0


ATTRS = ("x", "y", "scale", "angle", "opacity")


def ordered(keys: Sequence[Key]) -> list[Key]:
    """Sorted by time, one per moment (the last one given wins)."""
    by_time: dict[float, Key] = {}
    for k in keys:
        by_time[round(k.t, 3)] = replace(k, t=round(k.t, 3))
    return [by_time[t] for t in sorted(by_time)]


def _value(k: Key, attr: str) -> float:
    return float(getattr(k, attr))


def _ease(p: str, ease: str) -> str:
    """0..1 progress *p* eased (smooth: slow in and out)."""
    return f"(3*pow({p},2)-2*pow({p},3))" if ease == "smooth" else p


def expr(keys: Sequence[Key], attr: str, ease: str = "smooth", time: str = "t") -> str:
    """An FFmpeg expression of *time* for *attr*: held before the first key and
    after the last, eased between keys."""
    ks = ordered(keys)
    if not ks:
        raise ValueError("At least one keyframe is needed.")
    last = _value(ks[-1], attr)
    out = f"{last:.4f}"
    for a, b in reversed(list(itertools.pairwise(ks))):
        va, vb = _value(a, attr), _value(b, attr)
        if abs(va - vb) < 1e-9:
            seg = f"{va:.4f}"
        else:
            p = f"(({time})-{a.t:.3f})/{max(1e-3, b.t - a.t):.3f}"
            seg = f"({va:.4f}+({vb - va:.4f})*{_ease(p, ease)})"
        out = f"if(lt({time},{b.t:.3f}),{seg},{out})"
    first = _value(ks[0], attr)
    return f"if(lt({time},{ks[0].t:.3f}),{first:.4f},{out})"


def constant(keys: Sequence[Key], attr: str) -> bool:
    vals = {round(_value(k, attr), 6) for k in keys}
    return len(vals) <= 1


def value_at(keys: Sequence[Key], attr: str, t: float, ease: str = "smooth") -> float:
    """The same curve as :func:`expr`, worked out in Python (previews, tests)."""
    ks = ordered(keys)
    if t <= ks[0].t:
        return _value(ks[0], attr)
    for a, b in itertools.pairwise(ks):
        if t < b.t:
            p = (t - a.t) / max(1e-3, b.t - a.t)
            if ease == "smooth":
                p = 3 * p * p - 2 * p * p * p
            return _value(a, attr) + (_value(b, attr) - _value(a, attr)) * p
    return _value(ks[-1], attr)


@dataclass(frozen=True, slots=True)
class Layer:
    """How to put an overlay that moves by keyframes on the picture: filters
    for the overlay itself (size, turn, see-through, run per frame) and the
    overlay filter's x / y."""

    filters: str
    x: str
    y: str


def layer(keys: Sequence[Key], base: tuple[int, int], ease: str = "smooth") -> Layer:
    """*base*: the overlay's size at 100 % (even).  Its centre follows the keys;
    W / H are the picture's size and w / h the (scaled, turned) overlay's, as
    the overlay filter names them."""
    bw, bh = base
    parts = ["format=yuva420p"]
    top = max(k.scale for k in keys) / 100
    turns = not constant(keys, "angle") or abs(keys[0].angle) > 1e-6
    # a fixed canvas (big enough for the largest size, turned) the overlay is
    # centred on each frame: the frames after it never change size
    side = int((math.hypot(bw, bh) if turns else max(bw, bh)) * top) // 2 * 2 + 2
    if not constant(keys, "scale"):
        sc = expr(keys, "scale", ease)
        parts.append(
            f"scale=w='max(2,trunc({bw}*({sc})/200)*2)':h='max(2,trunc({bh}*({sc})/200)*2)'"
            ":eval=frame"
        )
        parts.append(f"pad={side}:{side}:(ow-iw)/2:(oh-ih)/2:color=black@0:eval=frame")
    elif abs(keys[0].scale - 100) > 1e-6:
        k = keys[0].scale / 100
        parts.append(f"scale={max(2, int(bw * k) // 2 * 2)}:{max(2, int(bh * k) // 2 * 2)}")
    if turns:
        a = expr(keys, "angle", ease)
        parts.append(f"rotate=a='({a})*PI/180':ow={side}:oh={side}:fillcolor=none")
    if not constant(keys, "opacity"):
        o = expr(keys, "opacity", ease, time="T")
        parts.append(f"geq=lum='p(X,Y)':cb='p(X,Y)':cr='p(X,Y)':a='alpha(X,Y)*({o})'")
    elif keys[0].opacity < 0.999:
        parts.append(f"colorchannelmixer=aa={keys[0].opacity:.3f}")
    x = f"W*({expr(keys, 'x', ease)})/100-w/2"
    y = f"H*({expr(keys, 'y', ease)})/100-h/2"
    return Layer(",".join(parts), x, y)


def ass_events(
    keys: Sequence[Key],
    size: tuple[int, int],
    text: str,
    until: float,
    add: Callable[[float, float, str], object],
    ease: str = "smooth",
) -> int:
    """Text moving by keyframes for libass: one event per stretch between keys,
    \\move-ing and \\t-ransforming (size, turn, see-through) from one to the
    next; held before the first key and after the last (until *until* s).
    *add(start, end, text)* adds an event; returns how many."""
    w, h = size
    ks = ordered(keys)
    accel = ",0.5" if ease == "smooth" else ""

    def look(k: Key) -> str:
        alpha = f"{max(0, min(255, round((1 - k.opacity) * 255))):02X}"
        return f"\\fscx{k.scale:.1f}\\fscy{k.scale:.1f}\\frz{-k.angle:.2f}\\alpha&H{alpha}&"

    def pos(k: Key) -> tuple[int, int]:
        return round(w * k.x / 100), round(h * k.y / 100)

    n = 0
    first = ks[0]
    if first.t > 0:
        x, y = pos(first)
        add(0.0, first.t, f"{{\\an5\\pos({x},{y}){look(first)}}}{text}")
        n += 1
    for a, b in itertools.pairwise(ks):
        (xa, ya), (xb, yb) = pos(a), pos(b)
        d = round((b.t - a.t) * 1000)
        tag = (
            f"{{\\an5\\move({xa},{ya},{xb},{yb},0,{d}){look(a)}\\t(0,{d}{accel},{look(b)})}}{text}"
        )
        add(a.t, b.t, tag)
        n += 1
    last = ks[-1]
    if until > last.t:
        x, y = pos(last)
        add(last.t, until, f"{{\\an5\\pos({x},{y}){look(last)}}}{text}")
        n += 1
    return n
