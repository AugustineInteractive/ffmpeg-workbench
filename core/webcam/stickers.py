"""
core/webcam/stickers.py - face stickers for Webcam Studio: hats, glasses,
ears, masks and more that sit on a face and move, grow and tilt with it, and
reactive ones that answer the face - open your mouth for a rainbow, fire or
bubbles; close your eyes for floating hearts or a sleepy "Zzz".

Every sticker is drawn here (no image files, so nothing to license), once,
on a canvas laid out round a standard face: the eyes 100 pixels apart, level,
centred at :data:`EYES`.  Each frame it is placed by the face's outer eye
corners (core/vision/faces.py) - a single similarity transform - and blended
in.  People's own PNG pictures work the same way, at a spot they choose.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from core.vision import cv2, faces
from core.webcam import names

Image = npt.NDArray[np.uint8]
Floats = npt.NDArray[np.float32]
_np: Any = np  # vstack's stubs are incomplete

SIZE: Final = (600, 760)  # canvas width, height
EYES: Final = (300.0, 360.0)  # the middle between the eyes, on the canvas
EYE_GAP: Final = 100.0  # canvas pixels between the middles of the eyes
#: the canvas spots of the face's points (for people's own stickers)
ANCHORS: Final = {
    "top": (300.0, 190.0),  # top of the head
    "forehead": (300.0, 290.0),
    "eyes": EYES,
    "nose": (300.0, 410.0),
    "mouth": (300.0, 470.0),
    "chin": (300.0, 540.0),
    "neck": (300.0, 640.0),
}

#: id -> English name (the page translates them)
STICKERS: Final = names.STICKERS
#: id -> English name of the reactive effects
REACTIONS: Final = names.REACTIONS
MOUTH_OPEN: Final = 0.33  # Face.mouth_open above this counts as open
EYES_SHUT: Final = 0.13  # Face.eyes_open below this counts as shut


# ── drawing on the canvas ─────────────────────────────────────────────────────


def _canvas() -> Image:
    w, h = SIZE
    return np.zeros((h, w, 4), dtype=np.uint8)


def _c(colour: str, alpha: int = 255) -> tuple[int, int, int, int]:
    """'#RRGGBB' -> (B, G, R, A)."""
    c = colour.lstrip("#")
    return (int(c[4:6], 16), int(c[2:4], 16), int(c[0:2], 16), alpha)


def _poly(img: Image, pts: list[tuple[float, float]], colour: str, alpha: int = 255) -> None:
    cv2().fillPoly(
        img, [np.round(np.asarray(pts)).astype(np.int32)], _c(colour, alpha), lineType=16
    )


def _ellipse(
    img: Image,
    centre: tuple[float, float],
    axes: tuple[float, float],
    colour: str,
    *,
    angle: float = 0,
    alpha: int = 255,
    thick: int = -1,
) -> None:
    cv2().ellipse(
        img,
        (round(centre[0]), round(centre[1])),
        (round(axes[0]), round(axes[1])),
        angle,
        0,
        360,
        _c(colour, alpha),
        thick,
        lineType=16,
    )


def _line(
    img: Image, a: tuple[float, float], b: tuple[float, float], colour: str, thick: int
) -> None:
    cv2().line(
        img, (round(a[0]), round(a[1])), (round(b[0]), round(b[1])), _c(colour), thick, lineType=16
    )


def _heart(img: Image, x: float, y: float, r: float, colour: str = "#FF2D6F") -> None:
    pts = [
        (
            x + r * 16 * math.sin(t) ** 3 / 16,
            y
            - r
            * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
            / 16,
        )
        for t in np.linspace(0, 2 * math.pi, 40)
    ]
    _poly(img, pts, colour)


def _star(
    img: Image, x: float, y: float, r: float, colour: str = "#FFD43B", points: int = 5
) -> None:
    pts: list[tuple[float, float]] = []
    for i in range(points * 2):
        rr = r if i % 2 == 0 else r * 0.45
        a = -math.pi / 2 + i * math.pi / points
        pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
    _poly(img, pts, colour)


def _glasses(img: Image, r: float, frame: str, lens: str, lens_alpha: int, thick: int) -> None:
    for x in (248.0, 352.0):
        _ellipse(img, (x, 362), (r, r * 0.82), lens, alpha=lens_alpha)
        _ellipse(img, (x, 362), (r, r * 0.82), frame, thick=thick)
    _line(img, (248 + r, 356), (352 - r, 356), frame, thick)
    _line(img, (248 - r, 352), (175, 340), frame, thick)
    _line(img, (352 + r, 352), (425, 340), frame, thick)


def _sunglasses(img: Image) -> None:
    for x in (246.0, 354.0):
        _poly(
            img,
            [(x - 46, 338), (x + 44, 338), (x + 38, 382), (x - 10, 392), (x - 42, 372)],
            "#111111",
            235,
        )
        _poly(img, [(x - 34, 344), (x - 10, 344), (x - 30, 362)], "#FFFFFF", 90)
    _line(img, (288, 346), (312, 346), "#111111", 8)
    _line(img, (200, 344), (172, 336), "#111111", 8)
    _line(img, (400, 344), (428, 336), "#111111", 8)


def _party_hat(img: Image) -> None:
    pts = [(300.0, 60.0), (230.0, 255.0), (370.0, 255.0)]
    _poly(img, pts, "#7B5CFF")
    for i, colour in enumerate(("#FFD43B", "#FF5C8A", "#3BD4FF")):
        y = 110 + i * 50
        half = (y - 60) / 195 * 70
        _line(img, (300 - half, y + 12), (300 + half, y - 12), colour, 9)
    _ellipse(img, (300, 255), (72, 12), "#FFD43B")
    _ellipse(img, (300, 58), (18, 18), "#FF5C8A")


def _crown(img: Image) -> None:
    pts = [
        (210.0, 250.0),
        (210.0, 160.0),
        (245.0, 205.0),
        (275.0, 140.0),
        (300.0, 195.0),
        (325.0, 140.0),
        (355.0, 205.0),
        (390.0, 160.0),
        (390.0, 250.0),
    ]
    _poly(img, pts, "#F5B700")
    _poly(img, [(210.0, 235.0), (390.0, 235.0), (390.0, 255.0), (210.0, 255.0)], "#D89A00")
    for x, colour in ((245, "#E8344E"), (300, "#2E86FF"), (355, "#2EC27E")):
        _ellipse(img, (x, 222), (10, 10), colour)


def _top_hat(img: Image) -> None:
    _poly(img, [(240.0, 70.0), (360.0, 70.0), (365.0, 235.0), (235.0, 235.0)], "#1B1B1F")
    _poly(img, [(237.0, 195.0), (363.0, 195.0), (364.0, 222.0), (236.0, 222.0)], "#B3122E")
    _ellipse(img, (300, 238), (110, 18), "#1B1B1F")


def _cowboy(img: Image) -> None:
    _ellipse(img, (300, 240), (175, 34), "#8A5A2B")
    _poly(
        img,
        [
            (225.0, 238.0),
            (240.0, 130.0),
            (280.0, 150.0),
            (300.0, 120.0),
            (320.0, 150.0),
            (360.0, 130.0),
            (375.0, 238.0),
        ],
        "#A0692F",
    )
    _poly(img, [(228.0, 210.0), (372.0, 210.0), (374.0, 228.0), (226.0, 228.0)], "#3B2A1A")


def _halo(img: Image) -> None:
    _ellipse(img, (300, 150), (95, 24), "#FFE066", thick=12)
    _ellipse(img, (300, 150), (105, 30), "#FFF3B0", alpha=80, thick=6)


def _devil(img: Image) -> None:
    for side in (-1, 1):
        x = 300 + side * 85
        _poly(
            img, [(x - side * 28, 240.0), (x + side * 22, 235.0), (x + side * 55, 140.0)], "#D7263D"
        )


def _cat(img: Image) -> None:
    for side in (-1, 1):
        x = 300 + side * 95
        _poly(img, [(x - 50, 250.0), (x + 50, 250.0), (x + side * 30, 130.0)], "#3A3A3A")
        _poly(img, [(x - 28, 245.0), (x + 28, 245.0), (x + side * 22, 165.0)], "#FF9EB5")
        for dy in (-12, 4, 20):
            _line(
                img,
                (300 + side * 45, 440 + dy * 0.4),
                (300 + side * 150, 430 + dy * 1.6),
                "#2A2A2A",
                3,
            )
    _poly(img, [(285.0, 420.0), (315.0, 420.0), (300.0, 438.0)], "#FF6F91")


def _bunny(img: Image) -> None:
    for side in (-1, 1):
        x = 300 + side * 55
        _ellipse(img, (x + side * 10, 175), (34, 100), "#F4F4F4", angle=side * 12)
        _ellipse(img, (x + side * 10, 182), (17, 76), "#FFB6C8", angle=side * 12)


def _bear(img: Image) -> None:
    for side in (-1, 1):
        _ellipse(img, (300 + side * 120, 215), (48, 48), "#7A4E2D")
        _ellipse(img, (300 + side * 120, 215), (26, 26), "#C48B5C")
    _ellipse(img, (300, 425), (26, 18), "#3B2414")


def _flowers(img: Image) -> None:
    colours = ("#FF6F91", "#FFC75F", "#F9F871", "#C34A36", "#FF9671", "#D65DB1")
    for i in range(9):
        a = math.pi * (0.1 + 0.8 * i / 8)
        x, y = 300 - math.cos(a) * 165, 250 - math.sin(a) * 75
        for k in range(5):
            b = k * 2 * math.pi / 5
            _ellipse(
                img,
                (x + 15 * math.cos(b), y + 15 * math.sin(b)),
                (13, 13),
                colours[i % len(colours)],
            )
        _ellipse(img, (x, y), (9, 9), "#FFE066")
        if i < 8:
            _ellipse(img, (x + 18, y - 22), (12, 6), "#4CAF50", angle=-30)


def _moustache(img: Image) -> None:
    for side in (-1, 1):
        pts = (
            [(300.0, 448.0)]
            + [
                (300 + side * (10 + 70 * t), 448 - 18 * math.sin(t * math.pi) + 22 * t * t)
                for t in np.linspace(0, 1, 12)
            ]
            + [(300 + side * 72, 452.0), (300.0, 462.0)]
        )
        _poly(img, pts, "#3B2414")


def _clown(img: Image) -> None:
    _ellipse(img, (300, 420), (30, 30), "#E8233B")
    _ellipse(img, (290, 410), (9, 7), "#FFFFFF", alpha=170)


def _blush(img: Image) -> None:
    for side in (-1, 1):
        _ellipse(img, (300 + side * 95, 440), (34, 20), "#FF6F91", alpha=110)


def _beard(img: Image) -> None:
    pts = [
        (190.0, 400.0),
        (210.0, 500.0),
        (250.0, 580.0),
        (300.0, 625.0),
        (350.0, 580.0),
        (390.0, 500.0),
        (410.0, 400.0),
        (370.0, 470.0),
        (300.0, 500.0),
        (230.0, 470.0),
    ]
    _poly(img, pts, "#5A3A22")
    _ellipse(img, (300, 485), (42, 16), "#000000", alpha=0)


def _bowtie(img: Image) -> None:
    _poly(img, [(300.0, 640.0), (235.0, 610.0), (235.0, 670.0)], "#C8102E")
    _poly(img, [(300.0, 640.0), (365.0, 610.0), (365.0, 670.0)], "#C8102E")
    _ellipse(img, (300, 640), (14, 16), "#8E0B20")


def _googly(img: Image) -> None:
    for x, dx in ((250.0, -6.0), (350.0, 7.0)):
        _ellipse(img, (x, 360), (34, 34), "#FFFFFF")
        _ellipse(img, (x, 360), (34, 34), "#222222", thick=3)
        _ellipse(img, (x + dx, 374), (15, 15), "#111111")


def _heart_eyes(img: Image) -> None:
    for x in (250.0, 350.0):
        _heart(img, x, 365, 30)


def _star_eyes(img: Image) -> None:
    for x in (250.0, 350.0):
        _star(img, x, 362, 34)


def _censor(img: Image) -> None:
    _poly(img, [(185.0, 330.0), (415.0, 330.0), (415.0, 392.0), (185.0, 392.0)], "#000000")


def _monocle(img: Image) -> None:
    _ellipse(img, (352, 362), (36, 36), "#D4AF37", thick=6)
    _ellipse(img, (352, 362), (33, 33), "#CFE8FF", alpha=60)
    _line(img, (352, 398), (360, 520), "#D4AF37", 3)


def _eyepatch(img: Image) -> None:
    _ellipse(img, (252, 362), (40, 34), "#111111")
    _line(img, (210, 330), (420, 290), "#111111", 6)
    _line(img, (212, 372), (190, 410), "#111111", 6)


def _hero_mask(img: Image) -> None:
    pts = [
        (175.0, 345.0),
        (215.0, 320.0),
        (290.0, 330.0),
        (300.0, 345.0),
        (310.0, 330.0),
        (385.0, 320.0),
        (425.0, 345.0),
        (400.0, 395.0),
        (330.0, 400.0),
        (300.0, 380.0),
        (270.0, 400.0),
        (200.0, 395.0),
    ]
    _poly(img, pts, "#1E3A8A")
    for x in (250.0, 350.0):
        _ellipse(img, (x, 362), (24, 15), "#000000", alpha=0)


_DRAW: Final[dict[str, Callable[[Image], None]]] = {
    "sunglasses": _sunglasses,
    "nerd": lambda img: _glasses(img, 44, "#2B2B2B", "#BFE3FF", 50, 7),
    "monocle": _monocle,
    "eyepatch": _eyepatch,
    "hero_mask": _hero_mask,
    "party_hat": _party_hat,
    "crown": _crown,
    "top_hat": _top_hat,
    "cowboy": _cowboy,
    "halo": _halo,
    "devil": _devil,
    "cat": _cat,
    "bunny": _bunny,
    "bear": _bear,
    "flowers": _flowers,
    "moustache": _moustache,
    "clown": _clown,
    "blush": _blush,
    "beard": _beard,
    "bowtie": _bowtie,
    "googly": _googly,
    "heart_eyes": _heart_eyes,
    "star_eyes": _star_eyes,
    "censor": _censor,
}


@cache
def artwork(sticker: str) -> Image:
    """*sticker* drawn on the standard canvas (BGRA, drawn once)."""
    img = _canvas()
    _DRAW[sticker](img)
    return img


# ── placing on a face ─────────────────────────────────────────────────────────


def eye_centres(face: faces.Face) -> tuple[tuple[float, float], tuple[float, float]]:
    """The middles of the two eyes (picture-left first): the mesh's eye
    outlines averaged, else the detector's eye points."""
    if face.mesh is None:
        return face.eyes
    a = face.mesh[list(faces.LEFT_EYE)].mean(axis=0)
    b = face.mesh[list(faces.RIGHT_EYE)].mean(axis=0)
    first, second = (a, b) if a[0] <= b[0] else (b, a)
    return (float(first[0]), float(first[1])), (float(second[0]), float(second[1]))


def placement(face: faces.Face, scale: float = 1.0) -> Floats:
    """The 2x3 matrix taking the standard canvas onto *face*."""
    (x1, y1), (x2, y2) = eye_centres(face)
    k = math.hypot(x2 - x1, y2 - y1) / EYE_GAP * scale
    a = math.atan2(y2 - y1, x2 - x1)
    cos, sin = k * math.cos(a), k * math.sin(a)
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    ex, ey = EYES
    return np.asarray(
        [[cos, -sin, mx - cos * ex + sin * ey], [sin, cos, my - sin * ex - cos * ey]],
        dtype=np.float32,
    )


def blend(frame: Image, art: Image, matrix: Floats, opacity: float = 1.0) -> Image:
    """BGRA *art* warped by *matrix* onto *frame* (in place; returned)."""
    cv = cv2()
    h, w = frame.shape[:2]
    corners = (
        np.asarray(
            [
                [0, 0, 1],
                [art.shape[1], 0, 1],
                [0, art.shape[0], 1],
                [art.shape[1], art.shape[0], 1],
            ],
            dtype=np.float32,
        )
        @ matrix.T
    )
    x0, y0 = max(0, int(corners[:, 0].min())), max(0, int(corners[:, 1].min()))
    x1, y1 = min(w, int(corners[:, 0].max()) + 1), min(h, int(corners[:, 1].max()) + 1)
    if x1 <= x0 or y1 <= y0:
        return frame
    shifted = matrix.copy()
    shifted[:, 2] -= (x0, y0)
    warped = cv.warpAffine(
        art,
        shifted,
        (x1 - x0, y1 - y0),
        flags=cv.INTER_LINEAR,
        borderMode=cv.BORDER_CONSTANT,
        borderValue=(0, 0, 0, 0),
    )
    a = warped[:, :, 3:4].astype(np.float32) / 255 * opacity
    roi = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = np.rint(roi * (1 - a) + warped[:, :, :3].astype(np.float32) * a).astype(
        np.uint8
    )
    return frame


@dataclass
class Custom:
    """A person's own picture worn on the face: at *anchor* (ANCHORS), *size*
    times the width between the eyes, moved by *dx*, *dy* (in those widths)."""

    image: Image  # BGRA
    anchor: str = "forehead"
    size: float = 2.0
    dx: float = 0.0
    dy: float = 0.0

    def artwork(self) -> tuple[Image, Floats]:
        """The picture and the matrix putting it on the standard canvas."""
        h, w = self.image.shape[:2]
        k = EYE_GAP * self.size / max(1, w)
        ax, ay = ANCHORS.get(self.anchor, EYES)
        cx, cy = ax + self.dx * EYE_GAP, ay + self.dy * EYE_GAP
        m = np.asarray([[k, 0, cx - k * w / 2], [0, k, cy - k * h / 2]], dtype=np.float32)
        return self.image, m


def _compose(outer: Floats, inner: Floats) -> Floats:
    """outer ∘ inner, both 2x3 affine matrices."""
    a = _np.vstack([outer, [0, 0, 1]]).astype(np.float32)
    b = _np.vstack([inner, [0, 0, 1]]).astype(np.float32)
    out: Floats = (a @ b)[:2].astype(np.float32)
    return out


def wear(frame: Image, face: faces.Face, sticker: str | Custom, scale: float = 1.0) -> Image:
    """*sticker* (an id from STICKERS, or a Custom picture) on *face*."""
    place = placement(face, scale)
    if isinstance(sticker, Custom):
        art, inner = sticker.artwork()
        return blend(frame, art, _compose(place, inner))
    if sticker not in _DRAW:
        return frame
    return blend(frame, artwork(sticker), place)


# ── reactions ────────────────────────────────────────────────────────────────


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    size: float
    kind: str


@dataclass
class Reactor:
    """Runs one face's reactive effects frame after frame."""

    kinds: tuple[str, ...]
    particles: list[Particle] | None = None
    _rng: np.random.Generator | None = None

    def step(self, frame: Image, face: faces.Face, t: float, dt: float) -> Image:
        if self.particles is None:
            self.particles = []
            self._rng = np.random.default_rng()
        rng = self._rng
        assert rng is not None
        k = face.eye_distance / 60
        mouth = face.point(faces.LIP_BOTTOM)
        top = face.point(faces.FOREHEAD)
        open_mouth = face.mouth_open > MOUTH_OPEN
        shut = face.eyes_open < EYES_SHUT
        angle = math.radians(face.roll) + math.pi / 2
        if "rainbow" in self.kinds and open_mouth:
            frame = _rainbow(frame, mouth, angle, k, t)
        for kind, on, origin in (
            ("fire", open_mouth, mouth),
            ("bubbles", open_mouth, mouth),
            ("hearts", shut, top),
            ("sleepy", shut, top),
            ("sparkle", face.mouth_open > 0.12 and not open_mouth, top),
        ):
            if kind in self.kinds and on:
                for _ in range(3 if kind == "fire" else 1):
                    spread = rng.normal(0, 0.35)
                    speed = (5 if kind == "fire" else 2) * k
                    if kind in ("hearts", "sleepy", "sparkle"):
                        vx, vy = rng.normal(0, 0.6) * k, -1.6 * k
                    else:
                        vx, vy = math.cos(angle + spread) * speed, math.sin(angle + spread) * speed
                    self.particles.append(
                        Particle(
                            origin[0] + rng.normal(0, 6 * k),
                            origin[1],
                            vx,
                            vy,
                            1.0,
                            k * (1 + rng.random()),
                            kind,
                        )
                    )
        alive: list[Particle] = []
        for p in self.particles:
            p.x, p.y, p.life = (
                p.x + p.vx,
                p.y + p.vy,
                p.life - dt * (1.6 if p.kind == "fire" else 0.6),
            )
            if p.life > 0:
                _particle(frame, p)
                alive.append(p)
        self.particles = alive[-300:]
        return frame


def _rainbow(frame: Image, mouth: tuple[float, float], angle: float, k: float, t: float) -> Image:
    cv = cv2()
    h = frame.shape[0]
    colours = (
        (0, 0, 255),
        (0, 127, 255),
        (0, 255, 255),
        (0, 200, 0),
        (255, 80, 0),
        (130, 0, 75),
        (211, 0, 148),
    )
    length = h * 1.2
    width = 9 * k
    nx, ny = -math.sin(angle), math.cos(angle)
    over = frame.copy()
    for i, colour in enumerate(colours):
        off = (i - 3) * width
        wave = 6 * k * math.sin(t * 8 + i)
        a = (mouth[0] + nx * (off + wave), mouth[1] + ny * (off + wave))
        b = (
            a[0] + math.cos(angle) * length + nx * off * 3,
            a[1] + math.sin(angle) * length + ny * off * 3,
        )
        cv.line(
            over,
            (round(a[0]), round(a[1])),
            (round(b[0]), round(b[1])),
            colour,
            max(2, round(width * 1.1)),
            lineType=16,
        )
    return cv.addWeighted(over, 0.85, frame, 0.15, 0)


def _particle(frame: Image, p: Particle) -> None:
    cv = cv2()
    x, y = round(p.x), round(p.y)
    if not (0 <= x < frame.shape[1] and 0 <= y < frame.shape[0]):
        return
    s = max(2, round(p.size * 8))
    if p.kind == "fire":
        colour = (0, int(80 + 175 * p.life), 255)
        cv.circle(frame, (x, y), max(2, round(s * (0.5 + p.life))), colour, -1, lineType=16)
    elif p.kind == "bubbles":
        cv.circle(frame, (x, y), s, (255, 230, 180), 2, lineType=16)
        cv.circle(frame, (x - s // 3, y - s // 3), max(1, s // 4), (255, 255, 255), -1, lineType=16)
    elif p.kind == "hearts":
        art = np.zeros((s * 3, s * 3, 4), dtype=np.uint8)
        _heart(art, s * 1.5, s * 1.6, s * 1.2)
        art[:, :, 3] = (art[:, :, 3] * min(1.0, p.life * 1.5)).astype(np.uint8)
        blend(frame, art, np.asarray([[1, 0, x - s * 1.5], [0, 1, y - s * 1.5]], dtype=np.float32))
    elif p.kind == "sleepy":
        cv.putText(
            frame,
            "Z",
            (x, y),
            cv.FONT_HERSHEY_DUPLEX,
            s / 12,
            (255, 255, 255),
            max(1, s // 6),
            lineType=16,
        )
    elif p.kind == "sparkle":
        art = np.zeros((s * 3, s * 3, 4), dtype=np.uint8)
        _star(art, s * 1.5, s * 1.5, s * 1.3, "#FFF3B0", points=4)
        blend(frame, art, np.asarray([[1, 0, x - s * 1.5], [0, 1, y - s * 1.5]], dtype=np.float32))


def load_custom(path: str) -> Image | None:
    """A person's own sticker picture (PNG with see-through parts is best) as BGRA."""
    cv = cv2()
    img = cv.imread(path, cv.IMREAD_UNCHANGED)
    if img is None:
        return None
    if img.ndim == 2:
        img = cv.cvtColor(img, cv.COLOR_GRAY2BGRA)
    elif img.shape[2] == 3:
        img = cv.cvtColor(img, cv.COLOR_BGR2BGRA)
    longest = max(img.shape[:2])
    if longest > 800:
        k = 800 / longest
        img = cv.resize(img, None, fx=k, fy=k, interpolation=cv.INTER_AREA)
    out: Image = img
    return out
