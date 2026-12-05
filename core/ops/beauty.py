"""
core/ops/beauty.py - Beauty & Skin: faces retouched in every frame - skin
smoothed (texture kept, so it never looks plastic), its tone evened out,
eyes and teeth brightened, the lips tinted a chosen colour, and an optional
soft glow - only where the face mesh (core/vision/faces.py) says skin, eyes,
teeth and lips are.

Used by the Beauty & Skin tool and Webcam Studio's live "Beauty" setting.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from core.vision import cv2, faces, frames

Image = npt.NDArray[np.uint8]
Floats = npt.NDArray[np.float32]
WORK_SIDE = 360  # a face is retouched at most this big (the change is scaled up)


@dataclass(frozen=True)
class Look:
    smooth: float = 0.5  # 0..1 skin smoothing
    tone: float = 0.3  # 0..1 evening out redness and blotches
    eyes: float = 0.3  # 0..1 brighter, clearer eyes
    teeth: float = 0.3  # 0..1 whiter teeth (when the mouth is open)
    glow: float = 0.0  # 0..1 soft glow over the whole picture
    texture: float = 0.55  # 0..1 how much fine skin texture comes back
    lips: float = 0.0  # 0..1 how strongly the lips take on lip_colour
    lip_colour: str = "#b8325a"

    @property
    def nothing(self) -> bool:
        return max(self.smooth, self.tone, self.eyes, self.teeth, self.glow, self.lips) <= 0


def _blend(base: Floats, top: Floats, mask: Floats) -> Floats:
    m = mask[:, :, None]
    return (base * (1 - m) + top * m).astype(np.float32)


def _poly_mask(shape: tuple[int, int], pts: Floats, feather: int) -> Floats:
    cv = cv2()
    mask = np.zeros(shape, dtype=np.uint8)
    cv.fillPoly(mask, [np.round(pts).astype(np.int32)], 255)
    soft: Floats = (mask.astype(np.float32) / 255).astype(np.float32)
    if feather > 0:
        k = feather * 2 + 1
        soft = cv.GaussianBlur(soft, (k, k), 0)
    return soft


class Retoucher:
    """Retouches the frames of one video (or the camera), one after another."""

    def __init__(self, look: Look, *, finder: faces.FaceFinder | None = None) -> None:
        self.look = look
        self.finder = finder or faces.FaceFinder(mesh=True, smooth=0.5)
        self._cv = cv2()

    def __call__(self, image: Image, _n: int = 0, _t: float = 0.0) -> Image:
        return self.apply(image, self.finder.find(image))

    def apply(self, image: Image, found: list[faces.Face]) -> Image:
        """*image* with the faces in *found* retouched."""
        look = self.look
        out: Floats = image.astype(np.float32)
        for face in found:
            if face.mesh is None:
                continue
            out = self._face(out, image, face)
        if look.glow > 0:
            out = self._glow(out)
        return np.rint(np.minimum(np.maximum(out, np.float32(0)), np.float32(255))).astype(np.uint8)

    def _box(self, image: Image, face: faces.Face) -> tuple[int, int, int, int]:
        h, w = image.shape[:2]
        x, y, bw, bh = face.box
        pad = max(bw, bh) * 0.35
        return (
            max(0, int(x - pad)),
            max(0, int(y - pad)),
            min(w, int(x + bw + pad)),
            min(h, int(y + bh + pad)),
        )

    def _face(self, out: Floats, image: Image, face: faces.Face) -> Floats:
        """One face retouched.  A big face is retouched on a smaller copy and
        the change scaled up onto it (the change is smooth; its own fine
        texture stays sharp)."""
        cv = self._cv
        x0, y0, x1, y1 = self._box(image, face)
        if x1 - x0 < 16 or y1 - y0 < 16:
            return out
        mesh = face.mesh
        assert mesh is not None
        roi = image[y0:y1, x0:x1]
        part = out[y0:y1, x0:x1]
        local = mesh - np.asarray([x0, y0], dtype=np.float32)
        k = min(1.0, WORK_SIDE / max(roi.shape[:2]))
        if k >= 1:
            out[y0:y1, x0:x1] = self._retouch(part, roi, face, local)
            return out
        size = (max(1, round(roi.shape[1] * k)), max(1, round(roi.shape[0] * k)))
        small_roi = cv.resize(roi, size, interpolation=cv.INTER_AREA)
        small_part = cv.resize(part, size, interpolation=cv.INTER_AREA)
        done = self._retouch(small_part.copy(), small_roi, face, local * k)
        change = cv.resize(done - small_part, (roi.shape[1], roi.shape[0]))
        out[y0:y1, x0:x1] = part + change
        return out

    def _retouch(self, part: Floats, roi: Image, face: faces.Face, local: Floats) -> Floats:
        look = self.look
        shifted = faces.Face(face.box, face.score, face.five, local)
        size = roi.shape[:2]
        skin = faces.region_mask(roi.shape, shifted, feather=0.08)
        if look.smooth > 0:
            part = _blend(part, self._smoothed(roi), skin * look.smooth)
        if look.tone > 0:
            part = self._even(part, skin * look.tone)
        width = max(2, int(roi.shape[1] / 90))
        if look.eyes > 0:
            for eye in (faces.LEFT_EYE, faces.RIGHT_EYE):
                mask = _poly_mask(size, local[list(eye)], width)
                part = _blend(part, self._clearer(part), mask * look.eyes)
        if look.teeth > 0 and face.mouth_open > 0.12:
            mask = _poly_mask(size, local[list(faces.INNER_LIPS)], width)
            part = self._whiter(part, mask * look.teeth)
        if look.lips > 0:
            part = tint(part, lips_mask(size, local, width), look.lip_colour, look.lips)
        return part

    def _smoothed(self, roi: Image) -> Floats:
        """Edge-keeping smoothing, with some fine texture put back."""
        cv = self._cv
        src = roi.astype(np.float32) / 255
        radius = max(2, round(min(roi.shape[:2]) / 70))
        smooth = cv.ximgproc.guidedFilter(src, src, radius, 0.0012)
        detail = src - cv.GaussianBlur(src, (3, 3), 0)
        result: Floats = ((smooth + detail * self.look.texture) * 255).astype(np.float32)
        return result

    def _even(self, part: Floats, mask: Floats) -> Floats:
        """Blotches and redness evened out: colour (not light) blurred, red eased."""
        cv = self._cv
        lab = cv.cvtColor(
            np.rint(np.minimum(np.maximum(part, np.float32(0)), np.float32(255))).astype(np.uint8),
            cv.COLOR_BGR2LAB,
        ).astype(np.float32)
        k = max(5, round(min(part.shape[:2]) / 25) | 1)
        even = lab.copy()
        # colour only (light and shade stay), averaged over skin alone so the
        # background's colour never bleeds in at the face's edge
        weight = cv.GaussianBlur(mask, (k, k), 0) + 1e-4
        for ch in (1, 2):
            even[:, :, ch] = cv.GaussianBlur(lab[:, :, ch] * mask, (k, k), 0) / weight
        back = cv.cvtColor(np.rint(even).astype(np.uint8), cv.COLOR_LAB2BGR).astype(np.float32)
        return _blend(part, back, mask)

    def _clearer(self, part: Floats) -> Floats:
        """Brighter, crisper (for the eyes)."""
        cv = self._cv
        blur = cv.GaussianBlur(part, (0, 0), 2)
        sharp = part + (part - blur) * 0.8
        return (sharp * 1.12 + 6).astype(np.float32)

    def _whiter(self, part: Floats, mask: Floats) -> Floats:
        """Less yellow, a little lighter."""
        cv = self._cv
        lab = cv.cvtColor(
            np.rint(np.minimum(np.maximum(part, np.float32(0)), np.float32(255))).astype(np.uint8),
            cv.COLOR_BGR2LAB,
        ).astype(np.float32)
        lab[:, :, 2] = 128 + (lab[:, :, 2] - 128) * 0.35
        lab[:, :, 0] = np.minimum(lab[:, :, 0] * 1.12, np.float32(255))
        back = cv.cvtColor(np.rint(lab).astype(np.uint8), cv.COLOR_LAB2BGR).astype(np.float32)
        return _blend(part, back, mask)

    def _glow(self, out: Floats) -> Floats:
        """A soft bloom: the picture blurred, screened back on lightly."""
        cv = self._cv
        k = max(5, round(min(out.shape[:2]) / 30) | 1)
        blur = cv.GaussianBlur(out, (k, k), 0)
        screen = 255 - (255 - out) * (255 - blur) / 255
        a = self.look.glow * 0.5
        return (out * (1 - a) + screen * a).astype(np.float32)


def lips_mask(size: tuple[int, int], local: Floats, feather: int) -> Floats:
    """The lips alone: inside the outer lip line, outside the inner one (so an
    open mouth's teeth and tongue keep their colour)."""
    outer = _poly_mask(size, local[list(faces.LIPS)], feather)
    inner = _poly_mask(size, local[list(faces.INNER_LIPS)], max(1, feather // 2))
    return np.maximum(outer - inner, np.float32(0)).astype(np.float32)


def hex_lab(colour: str) -> tuple[float, float]:
    """The colour's a and b in OpenCV's 8-bit Lab (128 = neutral)."""
    c = colour.lstrip("#")
    if len(c) != 6:
        c = "b8325a"
    bgr = np.asarray([[[int(c[4:6], 16), int(c[2:4], 16), int(c[0:2], 16)]]], dtype=np.uint8)
    lab = cv2().cvtColor(bgr, cv2().COLOR_BGR2LAB)
    return float(lab[0, 0, 1]), float(lab[0, 0, 2])


def tint(part: Floats, mask: Floats, colour: str, strength: float) -> Floats:
    """*part* where *mask* says, coloured towards *colour*: its hue and
    colourfulness change, its light and shade (and so the lips' texture) stay."""
    cv = cv2()
    lab = cv.cvtColor(
        np.rint(np.minimum(np.maximum(part, np.float32(0)), np.float32(255))).astype(np.uint8),
        cv.COLOR_BGR2LAB,
    ).astype(np.float32)
    a, b = hex_lab(colour)
    lab[:, :, 1] = a
    lab[:, :, 2] = b
    back = cv.cvtColor(np.rint(lab).astype(np.uint8), cv.COLOR_LAB2BGR).astype(np.float32)
    return _blend(part, back, mask * min(max(strength, 0.0), 1.0) * 0.85)


def run(
    src: str,
    out: str,
    look: Look,
    how: frames.Output,
    *,
    window: tuple[float, float] = (0.0, 0.0),
    progress: Callable[[float], object] = lambda _f: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> bool:
    """Retouch every frame of *src* into *out*; False when cancelled."""
    clip = frames.open_clip(src, start=window[0], length=window[1])
    return frames.run(clip, out, Retoucher(look), how, progress=progress, cancelled=cancelled)


def preview(src: str, at: float, look: Look, max_side: int = 640) -> Image:
    """One retouched frame."""
    clip = frames.open_clip(src, start=at, length=0.2, max_side=max_side)
    image = next(frames.frames(clip))
    return Retoucher(look, finder=faces.FaceFinder(mesh=True))(image)
