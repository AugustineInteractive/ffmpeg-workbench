"""
core/ops/rotate_flip.py - command builders for tabs/cutting/rotate_flip.py (also used by core/cli.py).

Pure functions: values in, FFmpeg arguments out - no widgets, no Tk.
"""

from __future__ import annotations

import math

from core import ffmpeg as ff


def straighten_zoom(degrees: float, width: int, height: int) -> float:
    """How much a picture turned by *degrees* must grow so its corners never
    show (the frame's corners stay inside the turned picture)."""
    a = math.radians(abs(degrees))
    c, s = math.cos(a), math.sin(a)
    return max(c + height / width * s, c + width / height * s)


def straighten_chain(degrees: float, width: int, height: int) -> str:
    """Turn by *degrees* (clockwise; a tilted horizon) and zoom just enough to
    fill the frame - the size stays *width* x *height*."""
    if abs(degrees) < 0.01:
        return ""
    z = straighten_zoom(degrees, width, height)
    return (
        f"rotate=a={math.radians(degrees):.6f}:ow=iw:oh=ih:bilinear=1,"
        f"scale=trunc(iw*{z:.5f}/2)*2:trunc(ih*{z:.5f}/2)*2,crop={width}:{height}"
    )


def reencode_chain(
    rot_cw: int, hflip: bool, vflip: bool, straighten: tuple[float, int, int] | None = None
) -> str:
    """Pixel filters: straighten by a few degrees (*straighten*: degrees and the
    picture's size as displayed), rotate clockwise by *rot_cw*, then mirror."""
    parts = [straighten_chain(*straighten)] if straighten and abs(straighten[0]) >= 0.01 else []
    parts += {90: ["transpose=clock"], 180: ["hflip", "vflip"], 270: ["transpose=cclock"]}.get(
        rot_cw % 360, []
    )
    if hflip:
        parts.append("hflip")
    if vflip:
        parts.append("vflip")
    return ",".join(parts)


def lossless_args(existing_cw: int, rot_cw: int, hflip: bool, vflip: bool) -> list[str]:
    """Input options that rewrite the orientation flag (display matrix): the
    total rotation, then mirroring as displayed (verified against the pixel
    filters for all 16 combinations, including already-rotated sources)."""
    total_cw = (existing_cw + rot_cw) % 360
    args = ["-display_rotation:v:0", str((-total_cw) % 360)]
    if hflip:
        args.append("-display_hflip:v:0")
    if vflip:
        args.append("-display_vflip:v:0")
    return args


def lossless_cmd(
    src: str, out: str, existing_cw: int, rot_cw: int, hflip: bool, vflip: bool
) -> list[str]:
    """Rotated and flipped by the orientation flag alone: every stream copied."""
    flags = lossless_args(existing_cw, rot_cw, hflip, vflip)
    return [
        ff.ffmpeg_path(),
        "-y",
        *flags,
        "-i",
        src,
        "-map",
        "0",
        "-c",
        "copy",
        "-map_metadata",
        "0",
        out,
    ]
