"""
core/webcam/looks.py - how a Webcam Studio layer looks: the camera controls
people expect (mirror, rotate, zoom and pan, face-following framing,
brightness, contrast, saturation, warmth, tint, exposure, sharpness, a
low-light boost) and live effects, from black-and-white to a time-warp scan.

Everything works on BGR NumPy pictures and is quick enough to run on every
frame.  Effects that remember earlier frames (trails, time warp) keep their
memory in an :class:`FxState`, one per layer.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from core.vision import cv2, faces
from core.webcam import names

Image = npt.NDArray[np.uint8]
Floats = npt.NDArray[np.float32]
_np: Any = np  # roll / hstack / vstack: their stubs are incomplete


@dataclass(frozen=True)
class Adjust:
    mirror: bool = False
    flip: bool = False
    rotate: int = 0  # 0, 90, 180, 270 (clockwise)
    zoom: float = 1.0  # 1..4 digital zoom
    pan_x: float = 0.0  # -1..1 where the zoomed view sits
    pan_y: float = 0.0
    follow_face: bool = False  # keep the face centred (zooms in a little)
    brightness: float = 0.0  # -1..1
    contrast: float = 0.0  # -1..1
    saturation: float = 0.0  # -1..1
    warmth: float = 0.0  # -1 (cool) .. 1 (warm)
    tint: float = 0.0  # -1 (green) .. 1 (magenta)
    exposure: float = 0.0  # -1..1 (gamma)
    sharpness: float = 0.0  # 0..1
    low_light: bool = False  # lift the shadows, even the light (CLAHE)

    @property
    def plain(self) -> bool:
        return self == Adjust()


#: the live effects: id -> English name (the page translates them)
EFFECTS: Final = names.EFFECTS


@dataclass
class FxState:
    """What an effect remembers between frames (per layer)."""

    trail: Floats | None = None
    warp: Image | None = None
    warp_start: float = -1.0
    warp_line: int = 0
    framing: tuple[float, float, float] | None = None  # face-following: centre x, y, size
    finder: faces.FaceFinder | None = None
    extra: dict[str, float] = field(default_factory=dict[str, float])


# ── the camera controls ───────────────────────────────────────────────────────


def orient(image: Image, a: Adjust) -> Image:
    cv = cv2()
    if a.rotate == 90:
        image = cv.rotate(image, cv.ROTATE_90_CLOCKWISE)
    elif a.rotate == 180:
        image = cv.rotate(image, cv.ROTATE_180)
    elif a.rotate == 270:
        image = cv.rotate(image, cv.ROTATE_90_COUNTERCLOCKWISE)
    if a.mirror:
        image = cv.flip(image, 1)
    if a.flip:
        image = cv.flip(image, 0)
    return image


def frame(image: Image, a: Adjust, state: FxState) -> Image:
    """Zoom, pan, and face-following framing (the picture keeps its size)."""
    cv = cv2()
    h, w = image.shape[:2]
    zoom = max(1.0, a.zoom)
    cx, cy = 0.5 + a.pan_x * 0.5 * (1 - 1 / zoom), 0.5 + a.pan_y * 0.5 * (1 - 1 / zoom)
    if a.follow_face:
        zoom = max(zoom, 1.35)
        cx, cy = _face_centre(image, state, (cx, cy))
    if zoom <= 1.001:
        return image
    cw, ch = w / zoom, h / zoom
    x0 = min(max(0.0, cx * w - cw / 2), w - cw)
    y0 = min(max(0.0, cy * h - ch / 2), h - ch)
    crop = image[int(y0) : int(y0 + ch), int(x0) : int(x0 + cw)]
    out: Image = cv.resize(crop, (w, h), interpolation=cv.INTER_LINEAR)
    return out


def _face_centre(
    image: Image, state: FxState, fallback: tuple[float, float]
) -> tuple[float, float]:
    """Where the face is (eased, so the framing glides rather than jumps)."""
    if state.finder is None:
        state.finder = faces.FaceFinder(mesh=False, min_score=0.7)
    h, w = image.shape[:2]
    found = state.finder.find(image)
    if found:
        fx, fy = found[0].centre
        target = (fx / w, (fy - found[0].box[3] * 0.15) / h, found[0].box[2] / w)
    else:
        target = (fallback[0], fallback[1], 0.0)
    now = state.framing or target
    k = 0.12
    eased = (
        now[0] + (target[0] - now[0]) * k,
        now[1] + (target[1] - now[1]) * k,
        now[2] + (target[2] - now[2]) * k,
    )
    state.framing = eased
    return eased[0], eased[1]


def _lut(fn: Callable[[Floats], Any]) -> Image:
    x: Floats = (np.arange(256, dtype=np.float32) / 255).astype(np.float32)
    return np.rint(np.minimum(np.maximum(fn(x), np.float32(0)), np.float32(1)) * 255).astype(
        np.uint8
    )


def adjust(image: Image, a: Adjust) -> Image:
    """Light and colour, as a camera app's sliders."""
    cv = cv2()
    if a.low_light:
        lab = cv.cvtColor(image, cv.COLOR_BGR2LAB)
        clahe = cv.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
        lab[:, :, 0] = clahe.apply(lab[:, :, 0])
        image = cv.cvtColor(lab, cv.COLOR_LAB2BGR)
    if a.brightness or a.contrast or a.exposure:
        gamma = 2 ** (-a.exposure)
        c = 1 + a.contrast
        b = a.brightness * 0.35
        image = cv.LUT(image, _lut(lambda x: (np.power(x, gamma) - 0.5) * c + 0.5 + b))
    if a.warmth or a.tint:
        r = 1 + 0.18 * a.warmth + 0.06 * a.tint
        g = 1 - 0.12 * a.tint
        bl = 1 - 0.18 * a.warmth + 0.06 * a.tint
        image = cv.merge(
            [
                cv.LUT(ch, _lut(lambda x, k=k: x * k))
                for ch, k in zip(cv.split(image), (bl, g, r), strict=True)
            ]
        )
    if a.saturation:
        hsv = cv.cvtColor(image, cv.COLOR_BGR2HSV)
        hsv[:, :, 1] = cv.LUT(hsv[:, :, 1], _lut(lambda x: x * (1 + a.saturation)))
        image = cv.cvtColor(hsv, cv.COLOR_HSV2BGR)
    if a.sharpness > 0:
        blur = cv.GaussianBlur(image, (0, 0), 1.6)
        image = cv.addWeighted(image, 1 + a.sharpness * 1.2, blur, -a.sharpness * 1.2, 0)
    return image


# ── live effects ──────────────────────────────────────────────────────────────


def effect(image: Image, fx: str, t: float, state: FxState) -> Image:
    """*image* through live effect *fx* at *t* seconds."""
    fn = _EFFECTS.get(fx)
    return fn(image, t, state) if fn is not None else image


def _mono(image: Image, _t: float, _s: FxState) -> Image:
    cv = cv2()
    return cv.cvtColor(cv.cvtColor(image, cv.COLOR_BGR2GRAY), cv.COLOR_GRAY2BGR)


def _matrix(image: Image, m: list[list[float]]) -> Image:
    cv = cv2()
    out = cv.transform(image.astype(np.float32), np.asarray(m, dtype=np.float32))
    return np.rint(np.minimum(np.maximum(out, np.float32(0)), np.float32(255))).astype(np.uint8)


def _sepia(image: Image, _t: float, _s: FxState) -> Image:
    return _matrix(image, [[0.131, 0.534, 0.272], [0.168, 0.686, 0.349], [0.189, 0.769, 0.393]])


def _vintage(image: Image, t: float, s: FxState) -> Image:
    cv = cv2()
    warm = _matrix(image, [[0.75, 0.1, 0.05], [0.05, 0.85, 0.1], [0.05, 0.15, 0.9]])
    faded = cv.addWeighted(warm, 0.85, np.full_like(warm, 30), 1, 0)
    return _vignette(_grain(faded, 10), 0.5)


def _cool(image: Image, _t: float, _s: FxState) -> Image:
    return adjust(image, Adjust(warmth=-0.7, contrast=0.1))


def _warm(image: Image, _t: float, _s: FxState) -> Image:
    return _vignette(adjust(image, Adjust(warmth=0.8, saturation=0.15, brightness=0.05)), 0.35)


def _noir(image: Image, t: float, s: FxState) -> Image:
    return _vignette(adjust(_mono(image, t, s), Adjust(contrast=0.5)), 0.7)


def _cartoon(image: Image, _t: float, _s: FxState) -> Image:
    cv = cv2()
    small = cv.resize(image, None, fx=0.5, fy=0.5)
    colour = cv.bilateralFilter(small, 9, 60, 60)
    colour = cv.resize((colour // 32 * 32 + 16).astype(np.uint8), (image.shape[1], image.shape[0]))
    gray = cv.medianBlur(cv.cvtColor(image, cv.COLOR_BGR2GRAY), 5)
    edges = cv.adaptiveThreshold(gray, 255, cv.ADAPTIVE_THRESH_MEAN_C, cv.THRESH_BINARY, 9, 4)
    out: Image = cv.bitwise_and(colour, colour, mask=edges)
    return out


def _sketch(image: Image, _t: float, _s: FxState) -> Image:
    cv = cv2()
    gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
    blur = cv.GaussianBlur(255 - gray, (21, 21), 0)
    sketch = cv.divide(gray, 255 - blur, scale=256)
    return cv.cvtColor(sketch, cv.COLOR_GRAY2BGR)


def _comic(image: Image, t: float, s: FxState) -> Image:
    cv = cv2()
    toon = _cartoon(image, t, s)
    h, w = image.shape[:2]
    ys, xs = np.indices((h, w))
    dots = (((xs % 6) - 3) ** 2 + ((ys % 6) - 3) ** 2 < 5).astype(np.uint8)
    gray = cv.cvtColor(toon, cv.COLOR_BGR2GRAY)
    shade = (gray < 110) & (dots == 1)
    out = toon.copy()
    out[shade] = (out[shade] * 0.4).astype(np.uint8)
    return adjust(out, Adjust(saturation=0.5, contrast=0.2))


def _neon(image: Image, t: float, _s: FxState) -> Image:
    cv = cv2()
    gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
    edges = cv.Canny(cv.GaussianBlur(gray, (5, 5), 0), 50, 120)
    edges = cv.dilate(edges, np.ones((2, 2), np.uint8))
    hue = int((t * 40) % 180)
    hsv = np.zeros_like(image)
    hsv[:, :, 0] = (hue + (np.indices(gray.shape)[1] // 8)) % 180
    hsv[:, :, 1] = 255
    hsv[:, :, 2] = edges
    glow = cv.cvtColor(hsv, cv.COLOR_HSV2BGR)
    return cv.add(glow, cv.GaussianBlur(glow, (0, 0), 6))


def _pixel(image: Image, _t: float, _s: FxState) -> Image:
    cv = cv2()
    h, w = image.shape[:2]
    small = cv.resize(image, (max(1, w // 14), max(1, h // 14)), interpolation=cv.INTER_AREA)
    small = (small // 48 * 48 + 24).astype(np.uint8)
    return cv.resize(small, (w, h), interpolation=cv.INTER_NEAREST)


def _posterize(image: Image, _t: float, _s: FxState) -> Image:
    return adjust((image // 64 * 85).astype(np.uint8), Adjust(saturation=0.6))


def _thermal(image: Image, _t: float, _s: FxState) -> Image:
    cv = cv2()
    gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
    return cv.applyColorMap(cv.GaussianBlur(gray, (7, 7), 0), cv.COLORMAP_INFERNO)


def _night(image: Image, t: float, _s: FxState) -> Image:
    cv = cv2()
    gray = cv.equalizeHist(cv.cvtColor(image, cv.COLOR_BGR2GRAY))
    green = cv.merge([gray // 5, gray, gray // 4])
    out = _grain(green, 18)
    h = out.shape[0]
    out[np.arange(h) % 3 == 0] = (out[np.arange(h) % 3 == 0] * 0.75).astype(np.uint8)
    return _vignette(out, 0.9)


def _vhs(image: Image, t: float, _s: FxState) -> Image:
    cv = cv2()
    b, g, r = cv.split(image)
    shift = 3 + int(2 * math.sin(t * 7))
    r = _np.roll(r, shift, axis=1)
    b = _np.roll(b, -shift, axis=1)
    out = cv.merge([b, g, r])
    h = out.shape[0]
    band = int((t * 90) % h)
    out[band : band + 6] = _np.roll(out[band : band + 6], 12, axis=1)
    out[np.arange(h) % 2 == 0] = (out[np.arange(h) % 2 == 0] * 0.88).astype(np.uint8)
    return _grain(adjust(out, Adjust(saturation=0.2, contrast=-0.1)), 8)


def _glitch(image: Image, t: float, _s: FxState) -> Image:
    rng = np.random.default_rng(int(t * 12))
    out = image.copy()
    h = out.shape[0]
    for _ in range(int(rng.integers(2, 7))):
        y = int(rng.integers(0, max(1, h - 20)))
        hh = int(rng.integers(4, 24))
        out[y : y + hh] = _np.roll(out[y : y + hh], int(rng.integers(-40, 40)), axis=1)
    out[:, :, 2] = _np.roll(out[:, :, 2], int(rng.integers(-8, 8)), axis=1)
    return out


def _mirror(image: Image, _t: float, _s: FxState) -> Image:
    w = image.shape[1]
    out = image.copy()
    out[:, w // 2 :] = image[:, : w - w // 2][:, ::-1]
    return out


def _kaleido(image: Image, _t: float, _s: FxState) -> Image:
    h, w = image.shape[:2]
    q = image[: h // 2, : w // 2]
    top = _np.hstack([q, q[:, ::-1]])
    out = _np.vstack([top, top[::-1]])
    cv = cv2()
    return cv.resize(out, (w, h))


def _trails(image: Image, _t: float, s: FxState) -> Image:
    now = image.astype(np.float32)
    if s.trail is None or s.trail.shape != now.shape:
        s.trail = now
    s.trail = (s.trail * 0.82 + now * 0.18).astype(np.float32)
    mixed = np.maximum(now * 0.6 + s.trail * 0.4, s.trail * 0.9)
    return np.rint(np.minimum(mixed, np.float32(255))).astype(np.uint8)


def _timewarp(image: Image, t: float, s: FxState) -> Image:
    """The scan: a line moves down; above it the picture stays as it was when
    the line passed (then it starts again)."""
    h = image.shape[0]
    period = 6.0
    if (
        s.warp is None
        or s.warp.shape != image.shape
        or t - s.warp_start > period + 1.5
        or t < s.warp_start
    ):
        s.warp, s.warp_start, s.warp_line = image.copy(), t, 0
    line = min(h, int((t - s.warp_start) / period * h))
    if line > s.warp_line:
        s.warp[s.warp_line : line] = image[s.warp_line : line]
        s.warp_line = line
    out = image.copy()
    out[:line] = s.warp[:line]
    if line < h:
        out[max(0, line - 2) : line + 2] = (40, 220, 255)
    return out


def _invert(image: Image, _t: float, _s: FxState) -> Image:
    return (255 - image).astype(np.uint8)


def _emboss(image: Image, _t: float, _s: FxState) -> Image:
    cv = cv2()
    k = np.asarray([[-2, -1, 0], [-1, 1, 1], [0, 1, 2]], dtype=np.float32)
    gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
    out = cv.filter2D(gray, -1, k, delta=64)
    return cv.cvtColor(out, cv.COLOR_GRAY2BGR)


def _dreamy(image: Image, _t: float, _s: FxState) -> Image:
    cv = cv2()
    blur = cv.GaussianBlur(image, (0, 0), 8)
    return cv.addWeighted(image, 0.55, blur, 0.6, 8)


def _grain(image: Image, amount: float) -> Image:
    noise = np.random.default_rng().normal(0, amount, image.shape[:2]).astype(np.float32)
    out = image.astype(np.float32) + noise[:, :, None]
    return np.rint(np.minimum(np.maximum(out, np.float32(0)), np.float32(255))).astype(np.uint8)


def _vignette(image: Image, strength: float) -> Image:
    h, w = image.shape[:2]
    ys = np.linspace(-1, 1, h, dtype=np.float32)[:, None]
    xs = np.linspace(-1, 1, w, dtype=np.float32)[None, :]
    mask = 1 - strength * np.minimum(np.float32(1), (xs * xs + ys * ys) * 0.55)
    return np.rint(image.astype(np.float32) * mask[:, :, None]).astype(np.uint8)


_EFFECTS: Final[dict[str, Callable[[Image, float, FxState], Image]]] = {
    "mono": _mono,
    "sepia": _sepia,
    "vintage": _vintage,
    "cool": _cool,
    "warm": _warm,
    "noir": _noir,
    "cartoon": _cartoon,
    "sketch": _sketch,
    "comic": _comic,
    "neon": _neon,
    "pixel": _pixel,
    "posterize": _posterize,
    "thermal": _thermal,
    "night": _night,
    "vhs": _vhs,
    "glitch": _glitch,
    "mirror": _mirror,
    "kaleido": _kaleido,
    "trails": _trails,
    "timewarp": _timewarp,
    "invert": _invert,
    "emboss": _emboss,
    "blur": _dreamy,
}
