"""
core/ops/cutout.py - Background Remover: the person (or main subject) cut
out of every frame, and the background made see-through or replaced with a
colour, a blurred or black-and-white copy of itself, a picture or another
video - or just the mask itself, white on black, for an editor's track matte.

Uses the Vision pack (core/vision/matting.py) through core/vision/frames.py.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from core.vision import cv2, frames, harmonize, matting

Image = npt.NDArray[np.uint8]

BACKGROUNDS: Final = ("transparent", "colour", "blur", "grey", "mask", "image", "video")
#: what a see-through result can be saved as
ALPHA_EXTS: Final = tuple(frames.ALPHA_ENCODE)


@dataclass(frozen=True)
class Cutout:
    model: str = "people"  # matting.MODELS
    background: str = "transparent"  # BACKGROUNDS
    colour: str = "#00B140"
    picture: str = ""  # background image or video
    blur: int = 25  # strength of the blurred background
    steady: float = 0.3  # 0..0.8: how much each mask leans on the one before
    shrink: int = 0  # pixels taken off the cut-out's edge
    feather: int = 0  # pixels of softened edge
    match: float = 0.0  # 0..1: "Match the scene" for a picture or video behind (0 = off)
    match_grain: bool = False


def hex_bgr(colour: str) -> tuple[int, int, int]:
    c = colour.lstrip("#")
    if len(c) != 6:
        return (0, 177, 64)
    r, g, b = (int(c[i : i + 2], 16) for i in (0, 2, 4))
    return (b, g, r)


def alpha_out(cut: Cutout) -> bool:
    return cut.background == "transparent"


def check(cut: Cutout, out: str) -> str:
    """What is wrong with these settings: "no_picture", "not_alpha" or ""."""
    if cut.background in ("image", "video") and not os.path.isfile(cut.picture):
        return "no_picture"
    if alpha_out(cut) and os.path.splitext(out)[1].lower() not in ALPHA_EXTS:
        return "not_alpha"
    return ""


def _cover(image: Image, w: int, h: int) -> Image:
    """*image* scaled to cover w x h, centred and cropped."""
    cv = cv2()
    ih, iw = image.shape[:2]
    scale = max(w / iw, h / ih)
    nw, nh = max(w, round(iw * scale)), max(h, round(ih * scale))
    big: Image = cv.resize(image, (nw, nh), interpolation=cv.INTER_AREA)
    x, y = (nw - w) // 2, (nh - h) // 2
    return big[y : y + h, x : x + w]


def _behind(cut: Cutout, w: int, h: int) -> Callable[[Image], Image | tuple[int, int, int] | None]:
    """What goes behind each frame: frame -> background (or None: see-through)."""
    cv = cv2()
    if cut.background == "colour":
        colour = hex_bgr(cut.colour)
        return lambda _f: colour
    if cut.background == "blur":
        k = max(3, cut.blur * 2 + 1)
        return lambda f: cv.GaussianBlur(f, (k, k), 0)
    if cut.background == "grey":  # colour pop: the subject stays in colour
        return lambda f: cv.cvtColor(cv.cvtColor(f, cv.COLOR_BGR2GRAY), cv.COLOR_GRAY2BGR)
    if cut.background == "image":
        still = _cover(cv.imread(cut.picture, cv.IMREAD_COLOR), w, h)
        return lambda _f: still
    if cut.background == "video":
        loop = _looping(cut.picture, w, h)
        return lambda _f: next(loop)
    return lambda _f: None


def _looping(path: str, w: int, h: int) -> Iterator[Image]:
    """*path*'s frames covering w x h, over and over."""
    clip = frames.open_clip(path)
    while True:
        got = False
        for image in frames.frames(clip):
            got = True
            yield _cover(image, w, h)
        if not got:
            raise frames.FramesError(f"{path} gives no pictures")


def processor(cut: Cutout, w: int, h: int) -> frames.Process:
    """The per-frame work: mask, tidy its edge, put the frame over its background."""
    cv = cv2()
    matte = matting.Matte(cut.model, steady=cut.steady)
    behind = _behind(cut, w, h)

    def edge(mask: matting.Mask) -> matting.Mask:
        if cut.shrink > 0:
            k = cut.shrink * 2 + 1
            mask = cv.erode(mask, np.ones((k, k), np.uint8))
        if cut.feather > 0:
            k = cut.feather * 2 + 1
            mask = cv.GaussianBlur(mask, (k, k), 0)
        return mask

    scene = (
        harmonize.SceneMatch(strength=cut.match, grain=cut.match_grain)
        if cut.match > 0 and cut.background in ("image", "video")
        else None
    )

    def one(image: Image, _n: int, _t: float) -> Image:
        mask = edge(matte.mask(image))
        if cut.background == "mask":
            return matte_picture(mask)
        back = behind(image)
        if scene is not None and isinstance(back, np.ndarray):
            return scene.blend(image, mask, back)
        return matting.composite(image, mask, back)

    return one


def matte_picture(mask: matting.Mask) -> Image:
    """The mask as a picture: white where the subject is, black elsewhere."""
    grey = np.rint(mask * 255).astype(np.uint8)  # masks are 0..1
    return cv2().cvtColor(grey, cv2().COLOR_GRAY2BGR)


def run(
    src: str,
    out: str,
    cut: Cutout,
    how: frames.Output,
    *,
    window: tuple[float, float] = (0.0, 0.0),
    progress: Callable[[float], object] = lambda _f: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> bool:
    """Make *out*; False when cancelled.  *how*: the chosen encoder (a
    see-through result uses its container's alpha codec instead); *window*:
    (start, length) seconds, 0 length = to the end."""
    clip = frames.open_clip(src, start=window[0], length=window[1])
    if alpha_out(cut):
        how = frames.Output(frames.ALPHA_ENCODE[os.path.splitext(out)[1].lower()], alpha=True)
    return frames.run(
        clip,
        out,
        processor(cut, clip.width, clip.height),
        how,
        progress=progress,
        cancelled=cancelled,
    )


def preview(src: str, at: float, cut: Cutout, max_side: int = 640) -> Image:
    """One frame of the result (BGR; a see-through one shown on a checkerboard)."""
    clip = frames.open_clip(src, start=at, length=0.2, max_side=max_side)
    image = next(frames.frames(clip))
    result = processor(cut, clip.width, clip.height)(image, 0, at)
    if result.shape[2] == 4:
        return checker(result)
    return result


def checker(bgra: Image, square: int = 16) -> Image:
    """A see-through picture shown over a grey checkerboard."""
    h, w = bgra.shape[:2]
    ys, xs = np.indices((h, w))
    odd = ((ys // square + xs // square) % 2).astype(np.float32)
    board = (200 - 50 * odd).astype(np.float32)
    a = bgra[:, :, 3:4].astype(np.float32) / 255
    mixed = bgra[:, :, :3].astype(np.float32) * a + board[:, :, None] * (1 - a)
    return np.rint(mixed).astype(np.uint8)
