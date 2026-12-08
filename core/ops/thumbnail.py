"""
core/ops/thumbnail.py - the Thumbnail Maker (gui/pages/social/thumbnail/): one
frame (or one every few seconds) sized for a platform, adjusted, captioned.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import NamedTuple

from core import ffmpeg as ff
from core import filters as fl


class PictureFormat(NamedTuple):
    """One row of PICTURE_FORMATS: what the button shows, extension, FFmpeg arguments."""

    label: str
    ext: str
    args: tuple[str, ...]


#: picture format (the radio buttons' value) -> (what they show, extension, FFmpeg arguments)
PICTURE_FORMATS: dict[str, PictureFormat] = {
    "png": PictureFormat("PNG", ".png", ("-c:v", "png")),
    "jpg95": PictureFormat("JPEG (q95)", ".jpg", ("-c:v", "mjpeg", "-q:v", "2")),
    "jpg85": PictureFormat("JPEG (q85)", ".jpg", ("-c:v", "mjpeg", "-q:v", "5")),
    "webp": PictureFormat("WebP", ".webp", ("-c:v", "libwebp", "-quality", "90")),
}
TEXT_PLACES = {  # caption position -> (x, y)
    "center": ("(w-text_w)/2", "(h-text_h)/2"),
    "top": ("(w-text_w)/2", "h*0.05"),
    "bottom": ("(w-text_w)/2", "h-text_h-h*0.05"),
    "top-left": ("w*0.04", "h*0.05"),
    "top-right": ("w-text_w-w*0.04", "h*0.05"),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Caption:
    text: str
    size: str = "64"
    colour: str = "white"
    place: str = "center"
    outline: bool = True


class Fit(StrEnum):
    """How a frame of another shape fills a platform's size."""

    BARS = "bars"  # all of it, with black bars
    FILL = "fill"  # filling the picture, the edges cropped
    BLUR = "blur"  # all of it, over a blurred, enlarged copy of itself


def fit_filter(fit: Fit, w: int, h: int) -> str:
    """The frame fitted to *w* x *h* (one input, one output: fine in -vf)."""
    if fit is Fit.FILL:
        return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
    if fit is Fit.BLUR:
        return (
            f"split[thumb_a][thumb_b];[thumb_a]scale={w // 8}:{h // 8}:force_original_aspect_ratio=increase,"
            f"crop={w // 8}:{h // 8},gblur=sigma=4,eq=brightness=-0.06,scale={w}:{h}[thumb_bg];"
            f"[thumb_b]scale={w}:{h}:force_original_aspect_ratio=decrease[thumb_fg];"
            f"[thumb_bg][thumb_fg]overlay=(W-w)/2:(H-h)/2,setsar=1"
        )
    return (
        f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black"
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Look:
    size: tuple[int, int] = (0, 0)  # (0, 0) keeps the frame's own
    fit: Fit = Fit.BARS  # how a frame of another shape fills *size*
    brightness: float = 0.0
    contrast: float = 1.0
    saturation: float = 1.0
    caption: Caption | None = None


def look_filters(look: Look, folder: str) -> list[str]:
    """Fit (letterboxed) to the size, adjust, caption; the caption's text goes
    to a UTF-8 file in *folder*, so quotes, % and colons are all safe."""
    parts: list[str] = []
    w, h = look.size
    if w > 0 and h > 0:
        parts.append(fit_filter(look.fit, w, h))
    if look.brightness != 0.0 or look.contrast != 1.0 or look.saturation != 1.0:
        parts.append(
            f"eq=brightness={look.brightness}:contrast={look.contrast}:saturation={look.saturation}"
        )
    c = look.caption
    if c is not None:
        textfile = os.path.join(folder, "caption.txt")
        with open(textfile, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(c.text)
        x, y = TEXT_PLACES.get(c.place, TEXT_PLACES["center"])
        text = fl.DrawText(
            textfile=textfile,
            font="impact",
            fontsize=c.size,
            fontcolor=c.colour,
            x=x,
            y=y,
            borderw=4 if c.outline else 0,
            bordercolor="black",
        )
        parts.append(text.filter())
    return parts


def frame_cmd(
    src: str, at: float, duration: float, filters: Sequence[str], fmt_args: Sequence[str], out: str
) -> list[str]:
    """One picture at *at* seconds.  At the very end, the last half second is
    decoded, each frame overwriting the picture, so the final frame is what
    remains whatever the timestamps say."""
    if at >= duration - 0.5:
        cmd = [ff.ffmpeg_path(), "-y", "-sseof", "-0.5", "-i", src, "-an"]
    else:
        cmd = [ff.ffmpeg_path(), "-y", "-ss", ff.ts(at), "-i", src, "-frames:v", "1", "-an"]
    if filters:
        cmd += ["-vf", ",".join(filters)]
    return [*cmd, *fmt_args, "-update", "1", out]


def batch_cmd(
    src: str, interval: float, filters: Sequence[str], fmt_args: Sequence[str], pattern: str
) -> list[str]:
    """A picture every *interval* seconds, named by *pattern* (%04d)."""
    vf = ",".join([f"fps=1/{interval:g}", *filters])
    return [ff.ffmpeg_path(), "-y", "-i", src, "-an", "-vf", vf, *fmt_args, pattern]


#: how many moments "Suggest frames" offers
SUGGESTIONS = 6


def suggest_cmd(src: str, duration: float, count: int = SUGGESTIONS) -> list[str]:
    """Find *count* good thumbnail moments: the video split into *count*
    stretches, and in each FFmpeg's ``thumbnail`` filter picks the frame most
    like the stretch as a whole (not a blur, a flash or a fade); ``showinfo``
    says when each one is.  Frames are looked at 4 a second, small."""
    rate = 4
    per = max(2, int(duration * rate / max(1, count)))
    chain = f"fps={rate},scale=160:-2,thumbnail=n={per},showinfo"
    return [
        ff.ffmpeg_path(),
        "-hide_banner",
        "-nostdin",
        "-i",
        src,
        "-an",
        "-vf",
        chain,
        "-f",
        "null",
        "-",
    ]


def suggested_times(log: str) -> list[float]:
    """The moments in ``showinfo``'s log (stderr of :func:`suggest_cmd`)."""
    import re

    times = [float(m) for m in re.findall(r"pts_time:\s*([0-9.]+)", log)]
    return sorted(set(round(x, 2) for x in times))
