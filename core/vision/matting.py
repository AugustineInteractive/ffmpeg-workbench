"""
core/vision/matting.py - cutting the subject out of the background: an alpha
mask (0 background .. 1 subject) for each picture.

Two models:

* ``people`` - MODNet, made for people (portraits, presenters, webcams):
  fast, fine hair edges;
* ``anything`` - IS-Net (DIS), for any main subject - a product, a pet, a car:
  slower, works at 1024 x 1024.

The mask is refined at full size by a guided filter (edges follow the
picture's own edges), and in a video blended a little with the frame
before (*steady*), so it doesn't shimmer.
"""

from __future__ import annotations

from typing import Any, Final

import numpy as np
import numpy.typing as npt

from core.vision import cv2, session

Image = npt.NDArray[np.uint8]
Mask = npt.NDArray[np.float32]
_np: Any = np  # unique / concatenate / isin: their stubs are incomplete

MODELS: Final = {"people": "modnet.onnx", "anything": "isnet-general-use.onnx"}
PEOPLE_SIZE = 512  # MODNet's working size (the short side)
ANYTHING_SIZE = 1024


class Matte:
    """Masks for the pictures of one video (or the camera), one after another."""

    def __init__(
        self,
        kind: str = "people",
        *,
        steady: float = 0.3,
        refine: bool = True,
        work_size: int = PEOPLE_SIZE,
    ) -> None:
        if kind not in MODELS:
            raise ValueError(f"unknown matting model {kind!r}")
        self.kind = kind
        self.steady = steady
        self.refine = refine
        self.work_size = work_size  # people: the short side the model sees (live: smaller, faster)
        self._cv = cv2()
        self._net = session(MODELS[kind])
        self._input = self._net.get_inputs()[0].name
        self._previous: Mask | None = None

    def mask(self, image: Image) -> Mask:
        """*image*'s subject as a 0..1 float mask the size of the picture."""
        h, w = image.shape[:2]
        small = self._people(image) if self.kind == "people" else self._anything(image)
        alpha = self._cv.resize(small, (w, h), interpolation=self._cv.INTER_LINEAR)
        if self.refine:
            # a 0..1 guide: with 8-bit pixels this eps gives NaNs
            guide = self._cv.cvtColor(image, self._cv.COLOR_BGR2GRAY).astype(np.float32) / 255
            radius = max(2, round(min(w, h) / 180))
            alpha = self._cv.ximgproc.guidedFilter(guide, alpha, radius, 1e-4)
        mask: Mask = _limit(np.asarray(alpha, dtype=np.float32), 1.0)
        if self.kind == "people":
            mask = self._fill_holes(mask)
        before = self._previous
        if self.steady > 0 and before is not None and before.shape == mask.shape:
            mask = (mask * (1 - self.steady) + before * self.steady).astype(np.float32)
        self._previous = mask
        return mask

    def _fill_holes(self, mask: Mask) -> Mask:
        """A person has no holes in the middle: background patches that don't
        reach the picture's edge are part of them."""
        cv = self._cv
        background = (mask <= 0.5).astype(np.uint8)
        count, labels = cv.connectedComponents(background, connectivity=4)
        if count <= 2:
            return mask
        border = _np.unique(_np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
        holes = (labels > 0) & ~_np.isin(labels, border)
        if holes.any():
            mask = mask.copy()
            mask[holes] = 1.0
        return mask

    def _people(self, image: Image) -> Mask:
        h, w = image.shape[:2]
        scale = self.work_size / min(h, w)
        nw = max(32, round(w * scale / 32) * 32)
        nh = max(32, round(h * scale / 32) * 32)
        rgb = self._cv.resize(image, (nw, nh), interpolation=self._cv.INTER_AREA)[:, :, ::-1]
        x = (rgb.astype(np.float32) / 127.5 - 1.0).transpose(2, 0, 1)[None]
        out = self._net.run(None, {self._input: x})[0]
        return np.asarray(out, dtype=np.float32)[0, 0]

    def _anything(self, image: Image) -> Mask:
        rgb = self._cv.resize(
            image, (ANYTHING_SIZE, ANYTHING_SIZE), interpolation=self._cv.INTER_AREA
        )
        x = (rgb[:, :, ::-1].astype(np.float32) / 255.0 - 0.5).transpose(2, 0, 1)[None]
        out = np.asarray(self._net.run(None, {self._input: x})[0], dtype=np.float32)[0, 0]
        lo, hi = float(out.min()), float(out.max())
        return (out - lo) / (hi - lo) if hi > lo else np.zeros_like(out)


def composite(
    image: Image,
    alpha: Mask,
    background: Image | tuple[int, int, int] | None,
) -> Image:
    """*image* over *background* (a picture of the same size, a BGR colour,
    or None for BGRA with the mask as its transparency)."""
    h, w = image.shape[:2]
    if background is None:
        out = np.empty((h, w, 4), dtype=np.uint8)
        out[:, :, :3] = image
        out[:, :, 3] = np.round(alpha * 255).astype(np.uint8)
        return out
    back = np.empty_like(image)
    back[:] = background
    a = alpha[:, :, None]
    mixed = (image.astype(np.float32) * a + back.astype(np.float32) * (1 - a)).astype(np.float32)
    return np.rint(_limit(mixed, 255.0)).astype(np.uint8)


def _limit(x: Mask, top: float) -> Mask:
    """*x* kept within 0..*top* (np.clip's stubs are incomplete)."""
    return np.minimum(np.maximum(x, np.float32(0.0)), np.float32(top))
