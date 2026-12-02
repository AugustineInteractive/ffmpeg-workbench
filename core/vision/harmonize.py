"""
core/vision/harmonize.py - "Match the scene": a cut-out person (or thing)
made to look as if they were really there, in front of another picture or
video - their lighting and colour shifted towards the background's, light
from the side the background is brighter on, the background's light
wrapping round their edges, and its softness and grain.

    match = SceneMatch(strength=0.7)
    out = match.blend(person, mask, background)   # BGR pictures, 0..1 mask

Each frame's measurements are eased towards the last ones, so a busy
background doesn't make the person flicker.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

from core.vision import cv2

Image = npt.NDArray[np.uint8]
Mask = npt.NDArray[np.float32]
Floats = npt.NDArray[np.float32]
WORK_SIDE = 320  # the colour match is worked out at this size


@dataclass
class SceneMatch:
    strength: float = 0.6  # 0..1: how far the colour and light move towards the scene
    direction: bool = True  # light from the side the scene is brighter on
    wrap: float = 0.5  # 0..1: the scene's light round the edges
    soften: float = 0.0  # 0..1: blur the person like an out-of-focus scene
    grain: bool = False  # add the scene's noise
    ease: float = 0.85  # 0..1: how slowly the match follows changes in the scene
    _stats: Floats | None = field(default=None, init=False, repr=False)

    def blend(self, person: Image, mask: Mask, scene: Image) -> Image:
        """*person* matched to *scene*, then laid over it through *mask*."""
        cv = cv2()
        fg = self._colour(person, mask, scene)
        if self.direction:
            fg = self._side_light(fg, scene)
        if self.soften > 0:
            k = max(1, round(self.soften * min(person.shape[:2]) / 120)) * 2 + 1
            fg = cv.GaussianBlur(fg, (k, k), 0)
        if self.grain:
            fg = self._noise(fg, scene)
        a = mask[:, :, None]
        fg_f: Floats = fg.astype(np.float32)
        out: Floats = (fg_f * a + scene.astype(np.float32) * (1 - a)).astype(np.float32)
        if self.wrap > 0:
            out = self._light_wrap(out, mask, scene)
        return np.rint(np.minimum(np.maximum(out, np.float32(0)), np.float32(255))).astype(np.uint8)

    # ── the parts ────────────────────────────────────────────────────────────

    def _colour(self, person: Image, mask: Mask, scene: Image) -> Image:
        """The colour transfer, worked out on small copies (it is a smooth
        change) and the change added to the full-size person."""
        cv = cv2()
        h, w = person.shape[:2]
        k = min(1.0, WORK_SIDE / max(h, w))
        if k >= 1:
            return self._transfer(person, mask, scene)
        size = (max(1, round(w * k)), max(1, round(h * k)))
        small = cv.resize(person, size, interpolation=cv.INTER_AREA)
        moved = self._transfer(
            small, cv.resize(mask, size), cv.resize(scene, size, interpolation=cv.INTER_AREA)
        )
        change = cv.resize(moved.astype(np.float32) - small.astype(np.float32), (w, h))
        out = person.astype(np.float32) + change
        return np.rint(np.minimum(np.maximum(out, np.float32(0)), np.float32(255))).astype(np.uint8)

    def _transfer(self, person: Image, mask: Mask, scene: Image) -> Image:
        """Reinhard colour transfer in Lab: the person's mean and spread of
        lightness and colour moved towards the scene's, by *strength*."""
        cv = cv2()
        lab_p = cv.cvtColor(person, cv.COLOR_BGR2LAB).astype(np.float32)
        lab_s = cv.cvtColor(scene, cv.COLOR_BGR2LAB).astype(np.float32)
        inside = mask > 0.5
        if int(inside.sum()) < 50:
            return person
        p_mean = lab_p[inside].mean(axis=0)
        p_std = lab_p[inside].std(axis=0) + 1e-3
        s_mean = lab_s.reshape(-1, 3).mean(axis=0)
        s_std = lab_s.reshape(-1, 3).std(axis=0) + 1e-3
        now: Floats = np.asarray([*p_mean, *p_std, *s_mean, *s_std], dtype=np.float32)
        if self._stats is None:
            self._stats = now
        else:
            self._stats = (self._stats * self.ease + now * (1 - self.ease)).astype(np.float32)
        pm, ps, sm, ss = (self._stats[i * 3 : i * 3 + 3] for i in range(4))
        # spread: only part of the way (a flat scene mustn't flatten a face)
        ratio = 1 + (np.minimum(np.maximum(ss / ps, np.float32(0.5)), np.float32(2.0)) - 1) * 0.5
        moved = (lab_p - pm) * ratio + sm
        # lightness moves half as far as colour: a face must stay a face in a bright scene
        weight = np.asarray([0.45, 0.8, 0.8], dtype=np.float32) * self.strength
        mixed = lab_p + (moved - lab_p) * weight
        limited = np.minimum(np.maximum(mixed, np.float32(0)), np.float32(255)).astype(np.uint8)
        result: Image = cv.cvtColor(limited, cv.COLOR_LAB2BGR)
        return result

    def _side_light(self, fg: Image, scene: Image) -> Image:
        """A soft left-right (and top-bottom) gradient following where the scene is brighter."""
        cv = cv2()
        gray = cv.cvtColor(scene, cv.COLOR_BGR2GRAY).astype(np.float32)
        h, w = gray.shape
        left, right = float(gray[:, : w // 3].mean()), float(gray[:, -w // 3 :].mean())
        top, bottom = float(gray[: h // 3].mean()), float(gray[-h // 3 :].mean())
        lr = (right - left) / 255 * 0.6 * self.strength
        tb = (bottom - top) / 255 * 0.4 * self.strength
        xs = np.linspace(-1, 1, w, dtype=np.float32)[None, :]
        ys = np.linspace(-1, 1, h, dtype=np.float32)[:, None]
        gain = (1 + lr * xs + tb * ys).astype(np.float32)
        lit = fg.astype(np.float32) * gain[:, :, None]
        return np.rint(np.minimum(np.maximum(lit, np.float32(0)), np.float32(255))).astype(np.uint8)

    def _light_wrap(self, out: Floats, mask: Mask, scene: Image) -> Floats:
        """The scene's light, blurred, spilling just inside the person's edge."""
        cv = cv2()
        h, w = mask.shape
        k = max(3, round(min(h, w) / 40) | 1)
        glow = cv.GaussianBlur(scene, (k * 2 + 1, k * 2 + 1), 0).astype(np.float32)
        outside = cv.GaussianBlur(1 - mask, (k, k), 0)
        rim = (np.minimum(outside, np.float32(1)) * mask * self.wrap)[:, :, None]
        screen = 255 - (255 - out) * (255 - glow) / 255
        return (out * (1 - rim) + screen * rim).astype(np.float32)

    def _noise(self, fg: Image, scene: Image) -> Image:
        """Grain as strong as the scene's own (its fine detail's spread)."""
        cv = cv2()
        gray = cv.cvtColor(scene, cv.COLOR_BGR2GRAY).astype(np.float32)
        fine = gray - cv.GaussianBlur(gray, (5, 5), 0)
        amount = float(min(12.0, fine.std() * 0.8))
        if amount < 0.5:
            return fg
        noise = np.random.default_rng().normal(0, amount, fg.shape[:2]).astype(np.float32)
        grainy = fg.astype(np.float32) + noise[:, :, None]
        return np.rint(np.minimum(np.maximum(grainy, np.float32(0)), np.float32(255))).astype(
            np.uint8
        )
