"""
core/ops/text_remove.py - where the letters are, for the Text Blurrer's two
"Remove" kinds: the quick fill (FFmpeg's removelogo, from a mask image made
here - :func:`write_mask`) and the best-quality one (core/vision/textfill.py).
Both fill the letters in from the picture around them, so no blurred or
blacked-out box gives the text away.

The letters' shape comes from the video.  Text laid over a picture keeps its
edges in place while the picture moves, so the signed edges averaged over the
time the text shows leave its outline and little else (text_find does the same
on a coarse grid).  FFmpeg thickens that outline into solid letters.  When no
clear letter shape comes out (text that moves, a still and busy picture), the
whole box is filled in instead.

Pure apart from :func:`letter_mask`, which runs FFmpeg.
"""

from __future__ import annotations

import hashlib
import math
import os
from collections.abc import Callable

from core import ffmpeg as ff
from core import proc as _proc

#: Frames averaged for the outline (spread over the time the text shows)
MAX_FRAMES = 240
#: Edge strength (0-255, after GAIN) that counts as part of a letter's outline
EDGE = 60
GAIN = 6
#: A mask covering less of its box than this found no letters; more than
#: BUSY means the picture's own edges stayed put too: the whole box is filled
EMPTY = 0.02
BUSY = 0.7

Box = tuple[int, int, int, int]  # x, y, w, h in pixels


def grow_for(height: int) -> int:
    """Pixels the outline is thickened by: fills the strokes of letters and
    their soft edges (3 at 768 lines, more on bigger videos)."""
    return max(2, round(height / 256))


def mask_cmd(src: str, box: Box, start: float, end: float, height: int) -> list[str]:
    """The thickened steady outline inside *box* between *start* and *end*
    seconds, as raw grey frames (0 or 255) to stdout - the last one is the mask.
    *height*: the frame's height (how much to thicken)."""
    x, y, w, h = box
    span = max(0.25, end - start)
    rate = min(4.0, MAX_FRAMES / span)
    k = max(1, min(MAX_FRAMES, math.ceil(span * rate)))
    steady = f"tmix=frames={k},lut=y='min(255,abs(val-128)*{GAIN})'"
    grow = ",".join(["dilation"] * grow_for(height))
    graph = (
        f"fps={rate:.4f},crop={w}:{h}:{x}:{y},format=gray,split=2[a][b];"
        f"[a]convolution=0m='0 0 0 -1 0 1 0 0 0':0rdiv=0.5:0bias=128,{steady}[gx];"
        f"[b]convolution=0m='0 -1 0 0 0 0 0 1 0':0rdiv=0.5:0bias=128,{steady}[gy];"
        f"[gx][gy]blend=all_mode=lighten,lut=y='if(gte(val,{EDGE}),255,0)',{grow}"
    )
    head = [ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-loglevel", "error"]
    if span > 600:  # long: the keyframes are enough
        head += ["-skip_frame", "nokey"]
    return [
        *head,
        "-ss",
        f"{start:.3f}",
        "-t",
        f"{span:.3f}",
        "-i",
        src,
        "-an",
        "-sn",
        "-dn",
        "-filter_complex",
        graph,
        "-f",
        "rawvideo",
        "-pix_fmt",
        "gray",
        "-",
    ]


#: An enclosed gap is the inside of a letter (filled) when it's at most this
#: share of the box; bigger ones are picture between letters (left alone)
HOLE_SHARE = 0.03


def fill_holes(mask: bytes, w: int, h: int) -> bytes:
    """*mask* with the small gaps its outlines enclose filled too: the inside of
    a thick letter has no edges of its own, only its outline does."""
    out = bytearray(mask)
    seen = bytearray(w * h)
    limit = max(16, int(HOLE_SHARE * w * h))
    for start in range(w * h):
        if mask[start] or seen[start]:
            continue
        seen[start] = 1
        todo: list[int] = [start]
        part: list[int] = []
        edge = False
        while todo:
            i = todo.pop()
            part.append(i)
            r, c = divmod(i, w)
            if r in (0, h - 1) or c in (0, w - 1):
                edge = True
            for j in (i - w if r else -1, i + w if r < h - 1 else -1):
                if j >= 0 and not seen[j] and not mask[j]:
                    seen[j] = 1
                    todo.append(j)
            for j in (i - 1 if c else -1, i + 1 if c < w - 1 else -1):
                if j >= 0 and not seen[j] and not mask[j]:
                    seen[j] = 1
                    todo.append(j)
        if not edge and len(part) <= limit:
            for i in part:
                out[i] = 255
    return bytes(out)


def letters_or_box(mask: bytes, w: int = 0, h: int = 0) -> bytes:
    """*mask* (0 / 255 per pixel, *w* x *h*) with its letters filled in when it
    holds a clear letter shape, else the whole box (see EMPTY and BUSY)."""
    if w and h:
        mask = fill_holes(mask, w, h)
    share = mask.count(255) / max(1, len(mask))
    if EMPTY <= share <= BUSY:
        return mask
    return b"\xff" * len(mask)


def clamp_box(box: Box, frame: tuple[int, int]) -> Box:
    """*box* kept inside *frame*, at least 4 x 4 pixels."""
    x, y, w, h = box
    fw, fh = frame
    x, y = min(max(0, x), fw - 4), min(max(0, y), fh - 4)
    return x, y, max(4, min(w, fw - x)), max(4, min(h, fh - y))


def letter_mask(
    src: str,
    box: Box,
    start: float,
    end: float,
    height: int,
    cancelled: Callable[[], bool] | None = None,
) -> bytes:
    """The letters inside *box* (pixels) between *start* and *end* seconds:
    w x h bytes, 255 where something is to be filled in."""
    w, h = box[2], box[3]
    r = _proc.run(
        mask_cmd(src, box, start, end, height), timeout=None, text=False, cancel=cancelled
    )
    out = r.stdout or b""
    if r.returncode != 0 or len(out) < w * h:
        return b"\xff" * (w * h)
    return letters_or_box(out[-w * h :], w, h)


def frame_mask(inner: bytes, box: Box, frame: tuple[int, int]) -> bytes:
    """A binary PGM the size of *frame* with *inner* (box-sized) placed at *box*."""
    x, y, w, h = box
    fw, fh = frame
    blank = bytes(fw)
    rows = [
        bytes(x) + inner[(r - y) * w : (r - y + 1) * w] + bytes(fw - x - w)
        if y <= r < y + h
        else blank
        for r in range(fh)
    ]
    return f"P5\n{fw} {fh}\n255\n".encode() + b"".join(rows)


def write_mask(inner: bytes, box: Box, frame: tuple[int, int], folder: str) -> str:
    """*inner* as a frame-sized mask image for removelogo, in *folder* (one
    file per different mask); returns its path."""
    data = frame_mask(inner, box, frame)
    path = os.path.join(folder, hashlib.sha1(data).hexdigest()[:20] + ".pgm")
    if not os.path.isfile(path):
        os.makedirs(folder, exist_ok=True)
        with open(path + ".part", "wb") as fh:
            fh.write(data)
        os.replace(path + ".part", path)
    return path
