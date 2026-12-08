"""
core/ops/rotate_flip.py - command builders for gui/pages/cutting/rotate_flip.py (also used by core/cli/).

Pure functions: values in, FFmpeg arguments out - no widgets, no window.
"""

from __future__ import annotations

import math
import os
from collections.abc import Sequence
from dataclasses import dataclass

from core import encoders as enc
from core import ffmpeg as ff
from core.ops.batch_files import run_batch
from core.ops.shared import RenderJob
from core.queue_manager import TaskContext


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


#: containers whose orientation flag can be rewritten without re-encoding
LOSSLESS_CONTAINERS = ("mp4", "m4v", "mov", "mkv", "3gp")


def batch_extension(src: str, lossless: bool) -> str:
    """The extension of *src*'s turned copy in a batch: its own when the flag can
    be rewritten losslessly in it, otherwise .mp4 (re-encoded)."""
    ext = os.path.splitext(src)[1]
    return ext if lossless and ext.lower().lstrip(".") in LOSSLESS_CONTAINERS else ".mp4"


@dataclass(frozen=True, slots=True, kw_only=True)
class RotateBatch:
    """The same turn for many files: (source, output) *jobs* made in turn, each
    losslessly when *lossless* and its container allow (and there is no *tilt*),
    otherwise re-encoded with *venc* (an MP4 encoder); a file that fails is
    reported and the rest carry on."""

    jobs: Sequence[tuple[str, str]]
    rot_cw: int
    hflip: bool
    vflip: bool
    venc: enc.VideoEncode
    tilt: float = 0.0
    lossless: bool = True

    def _one(self, ctx: TaskContext, src: str, part: str) -> None:
        info = ff.probe(src)
        video = info.require_video()
        container = os.path.splitext(part)[1].lower().lstrip(".")
        turn = (self.rot_cw, self.hflip, self.vflip)
        if self.lossless and abs(self.tilt) < 0.01 and container in LOSSLESS_CONTAINERS:
            cmd = lossless_cmd(src, part, video.rotation, *turn)
        else:
            w, h = video.display_size
            tilt = (self.tilt, max(2, w // 2 * 2), max(2, h // 2 * 2))
            chain = reencode_chain(*turn, tilt if abs(self.tilt) >= 0.01 else None)
            job = RenderJob(src=src, info=info, out=part, name="Rotate & Flip", chain=chain)
            cmd = job.command(self.venc)
        ctx.run(cmd, duration=info.duration or None)

    def run(self, _p: object, _c: object, ctx: TaskContext) -> int:
        return run_batch(ctx, self.jobs, self._one, noun="files turned")
