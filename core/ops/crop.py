"""
core/ops/crop.py - command builders for gui/pages/cutting/crop/ (also used by core/cli/).

Pure functions: values in, FFmpeg arguments out - no widgets, no window.
"""

from __future__ import annotations


def fit_aspect(vw: int, vh: int, rw: int, rh: int) -> tuple[int, int, int, int]:
    """Largest centred rectangle of aspect rw:rh inside vw x vh (even sizes)."""
    if vw / vh > rw / rh:
        h = vh
        w = int(h * rw / rh)
    else:
        w = vw
        h = int(w * rh / rw)
    w, h = min(w, vw) // 2 * 2, min(h, vh) // 2 * 2
    return (vw - w) // 4 * 2, (vh - h) // 4 * 2, w, h


def glide(start: int, end: int, duration: float) -> str:
    """An FFmpeg expression moving from *start* to *end* over *duration* seconds,
    easing in and out (smoothstep), then staying at *end*."""
    if start == end or duration <= 0:
        return str(start)
    p = f"clip(t/{duration:.3f},0,1)"
    return f"{start}+({end - start})*{p}*{p}*(3-2*{p})"


def crop_chain(
    x: int,
    y: int,
    w: int,
    h: int,
    scale_to: tuple[int, int] | None = None,
    *,
    to: tuple[int, int] | None = None,
    duration: float = 0.0,
) -> str:
    """Cut out w x h at (x, y) - gliding to *to* over *duration* seconds when
    given (a pan); then, if asked, fit it (letterboxed) into *scale_to*."""
    if to is not None and to != (x, y) and duration > 0:
        chain = f"crop=w={w}:h={h}:x='{glide(x, to[0], duration)}':y='{glide(y, to[1], duration)}'"
    else:
        chain = f"crop={w}:{h}:{x}:{y}"
    if scale_to is not None:
        sw, sh = scale_to
        chain += f",scale={sw}:{sh}:force_original_aspect_ratio=decrease:flags=lanczos,pad={sw}:{sh}:(ow-iw)/2:(oh-ih)/2"
    return chain + ",setsar=1"
