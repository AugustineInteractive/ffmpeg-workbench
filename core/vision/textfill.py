"""
core/vision/textfill.py - the Text Blurrer's "Remove": the letters of each
chosen piece of text (their shape from core/ops/text_remove.py) are filled in
from the picture around them, frame by frame (core/vision/frames.py).

The fill is OpenCV's frequency selective reconstruction (xphoto, FSR): it
carries the lines and texture around a hole through it, where simpler fills
(FFmpeg's removelogo, OpenCV's Telea) smear it into soft blobs that show.
Only the letters are filled - the picture between them stays as it was.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from core.ops import text_remove as trm
from core.vision import cv2, frames

Image = npt.NDArray[np.uint8]

#: Picture around a patch given to the fill as well (pixels each side)
CONTEXT = 12
#: Frames filled side by side (OpenCV lets go of Python's lock while it works)
WORKERS = max(1, min(8, (os.cpu_count() or 2) - 1))


@dataclass(frozen=True)
class Patch:
    """Letters to fill in: their box (pixels of the frames), *mask* (h x w,
    255 = fill in) and when they show (*end* None = to the end)."""

    x: int
    y: int
    w: int
    h: int
    mask: bytes
    start: float = 0.0
    end: float | None = None

    def on(self, t: float) -> bool:
        return self.start - 0.05 <= t and (self.end is None or t <= self.end + 0.05)


def fill(image: Image, patches: Sequence[Patch], t: float) -> Image:
    """*image* with the patches showing at *t* filled in (a new picture when any is)."""
    live = [p for p in patches if p.on(t)]
    if not live:
        return image
    out = image.copy()
    fh, fw = out.shape[:2]
    for p in live:
        x0, y0 = max(0, p.x - CONTEXT), max(0, p.y - CONTEXT)
        x1, y1 = min(fw, p.x + p.w + CONTEXT), min(fh, p.y + p.h + CONTEXT)
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
        hole = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)  # 1 = fill in
        letters: Image = np.ndarray((p.h, p.w), dtype=np.uint8, buffer=p.mask)
        my0, mx0 = p.y - y0, p.x - x0
        hole[my0 : my0 + p.h, mx0 : mx0 + p.w] = (letters > 0).astype(np.uint8)
        out[y0:y1, x0:x1] = _fill_part(np.ascontiguousarray(out[y0:y1, x0:x1]), hole)
    return out


#: Holes bigger than this (pixels) are filled on a smaller copy and scaled
#: back: FSR's time grows with the hole, and big text would take seconds a frame
FULL_SIZE_HOLE = 12000


def _fill_part(part: Image, hole: Image) -> Image:
    """*part* with *hole* (1 = fill in) rebuilt from the rest of it."""
    cv = cv2()
    holes = int(hole.sum())
    if holes == 0:
        return part
    scale = min(1.0, (FULL_SIZE_HOLE / holes) ** 0.5)
    if scale > 0.9:
        done = np.zeros_like(part)
        cv.xphoto.inpaint(part, (1 - hole).astype(np.uint8), done, cv.xphoto.INPAINT_FSR_FAST)
        return done
    h, w = hole.shape
    sw, sh = max(4, round(w * scale)), max(4, round(h * scale))
    small = cv.resize(part, (sw, sh), interpolation=cv.INTER_AREA)
    small_hole = cv.resize(hole, (sw, sh), interpolation=cv.INTER_NEAREST)
    small_hole = cv.dilate(small_hole, np.ones((3, 3), np.uint8))  # cover the scaled edges
    done = np.zeros_like(small)
    cv.xphoto.inpaint(small, (1 - small_hole).astype(np.uint8), done, cv.xphoto.INPAINT_FSR_FAST)
    big = cv.resize(done, (w, h), interpolation=cv.INTER_CUBIC)
    result = part.copy()
    inside = hole.astype(bool)
    result[inside] = big[inside]
    return result


class Filler:
    """frames.Process: fills the patches in every frame of one video."""

    def __init__(self, patches: Sequence[Patch]) -> None:
        self.patches = list(patches)

    def __call__(self, image: Image, _n: int = 0, t: float = 0.0) -> Image:
        return fill(image, self.patches, t)


def patches_for(
    src: str,
    boxes: Sequence[tuple[float, float, float, float, float, float | None]],
    size: tuple[int, int],
    duration: float,
    cancelled: Callable[[], bool] | None = None,
) -> list[Patch]:
    """A patch for every box (x, y, w, h as shares of the frame, start, end)
    of *src*, in pixels of a *size* picture, with its letters found."""
    fw, fh = size
    out: list[Patch] = []
    for x, y, w, h, start, end in boxes:
        box = trm.clamp_box((round(x * fw), round(y * fh), round(w * fw), round(h * fh)), size)
        until = end if end is not None else duration
        mask = trm.letter_mask(src, box, start, until, fh, cancelled)
        out.append(Patch(*box, mask=mask, start=start, end=end))
    return out


def run(
    src: str,
    out: str,
    boxes: Sequence[tuple[float, float, float, float, float, float | None]],
    how: frames.Output,
    *,
    progress: Callable[[float], object] = lambda _f: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> bool:
    """*src* into *out* with the text in *boxes* removed; False when cancelled."""
    clip = frames.open_clip(src)
    patches = patches_for(src, boxes, (clip.width, clip.height), clip.duration, cancelled)
    return frames.run(
        clip, out, Filler(patches), how, progress=progress, cancelled=cancelled, workers=WORKERS
    )
