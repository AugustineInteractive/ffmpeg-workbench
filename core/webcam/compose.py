"""
core/webcam/compose.py - Webcam Studio's picture: its layers (a camera, a
video or a picture each) each made to look as chosen and laid on one canvas,
then the title and logo on top.

The same code makes the live preview, a live recording and - from an
editable take - the final render, so what is seen is what is saved.

* :class:`Layer` / :class:`Scene`: the settings - plain frozen values, made
  on the Tk thread and handed whole to the studio's loop;
* :class:`Compositor`: the per-layer things that remember (face finders,
  cut-out models, effect memories, sticker reactions) and :meth:`compose`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from core.ops import beauty as beauty_ops
from core.vision import cv2, faces, harmonize, matting
from core.webcam import faceswap, looks, names, overlays, sources, stickers

Image = npt.NDArray[np.uint8]
Floats = npt.NDArray[np.float32]

#: where a layer was drawn: (left, top, right, bottom) as shares of the picture
Box = tuple[float, float, float, float]

CUTOUTS: Final = ("none", "people", "green")  # what is taken out of a layer's background
LAYOUTS: Final = names.LAYOUTS


@dataclass(frozen=True)
class CustomSticker:
    path: str
    anchor: str = "forehead"
    size: float = 2.0


@dataclass(frozen=True)
class Layer:
    """One layer's settings: its source, its look and where it sits.  *key*
    says which layer it is when the layers change order (0: by its place)."""

    source: sources.Spec = field(default_factory=sources.Spec)
    key: int = 0
    visible: bool = True
    adjust: looks.Adjust = field(default_factory=looks.Adjust)
    effect: str = "none"
    beauty: beauty_ops.Look | None = None
    stickers: tuple[str, ...] = ()
    reactions: tuple[str, ...] = ()
    custom: tuple[CustomSticker, ...] = ()
    cutout: str = "none"  # CUTOUTS
    key_colour: str = "#00B140"
    key_range: float = 0.35  # how far from the key colour still counts as background
    behind: str = "scene"  # with a cut-out: "scene" (what's under it), "blur" (its own, blurred)
    match_scene: float = 0.0  # 0..1 light and colour like what is under it
    replace_face: bool = False  # this layer's chosen face becomes the camera layer's face
    face_target: tuple[float, float] = (0.5, 0.4)
    x: float = 0.5  # centre, share of the canvas
    y: float = 0.5
    size: float = 1.0  # width, share of the canvas
    height: float = 0.0  # height, share of the canvas (0: the same share as the width)
    fill: bool = True  # cover the area (cropping) rather than fit in it
    opacity: float = 1.0
    motion: str = "still"  # names.MOTION_NAMES: moves about the picture
    motion_speed: float = 1.0
    bounce_tint: bool = False  # a new colour at every bounce

    @property
    def needs_faces(self) -> bool:
        return bool(
            self.beauty or self.stickers or self.reactions or self.custom or self.replace_face
        )


@dataclass(frozen=True)
class Scene:
    width: int = 1280
    height: int = 720
    fps: int = 30
    layers: tuple[Layer, ...] = (Layer(),)  # bottom first
    backdrop: str = "#000000"
    title: overlays.Title = field(default_factory=overlays.Title)
    logo: overlays.Logo = field(default_factory=overlays.Logo)

    def with_layout(self, layout: str) -> Scene:
        """The layers moved to one of LAYOUTS."""
        spots = LAYOUTS.get(layout, LAYOUTS["full"])
        moved = tuple(
            replace_in(layer, x=spot[0], y=spot[1], size=spot[2], height=spot[3], fill=spot[4])
            for layer, spot in zip(self.layers, spots, strict=False)
        )
        return replace_in(self, layers=moved + self.layers[len(moved) :])


def layer_id(i: int, layer: Layer) -> int:
    """Who layer number *i* is: its key, or - with none - its place (negative)."""
    return layer.key if layer.key > 0 else -1 - i


def replace_in(obj: Any, **changes: Any) -> Any:
    from dataclasses import replace

    return replace(obj, **changes)


@dataclass
class _Live:
    """What one layer remembers from frame to frame."""

    fx: looks.FxState = field(default_factory=looks.FxState)
    finder: faces.FaceFinder | None = None
    matte: matting.Matte | None = None
    match: harmonize.SceneMatch | None = None
    reactor: stickers.Reactor | None = None
    replacer: faceswap.FaceReplacer | None = None
    retoucher: beauty_ops.Retoucher | None = None
    customs: dict[str, Image | None] = field(default_factory=dict[str, Image | None])
    faces: list[faces.Face] = field(default_factory=list[faces.Face])
    last_mask: matting.Mask | None = None
    frames: int = 0


class Compositor:
    """Makes the finished picture from each layer's newest frame."""

    def __init__(self, *, live: bool = True) -> None:
        self.live = live  # a smaller cut-out model input: quicker, for the camera
        self._layers: dict[int, _Live] = {}  # by layer_id: a layer's memory follows it
        self._t = 0.0
        self.placed: dict[int, Box] = {}  # where each layer was drawn last, by layer_id

    def _state(self, i: int, layer: Layer) -> _Live:
        return self._layers.setdefault(layer_id(i, layer), _Live())

    def _forget_gone(self, scene: Scene) -> None:
        """Let go of what layers no longer in the scene remembered."""
        ids = {layer_id(i, layer) for i, layer in enumerate(scene.layers)}
        for gone in set(self._layers) - ids:
            del self._layers[gone]

    def compose(self, scene: Scene, inputs: list[Image | None], t: float) -> Image:
        """*inputs*: each layer's newest frame (None: nothing yet)."""
        dt = max(1e-3, t - self._t) if self._t else 1 / max(1, scene.fps)
        self._t = t
        canvas = backdrop(scene.width, scene.height, scene.backdrop)
        self._forget_gone(scene)
        self.placed = {}
        swapping = any(layer.replace_face for layer in scene.layers)
        ready: list[Image | None] = []
        for i, (layer, raw) in enumerate(zip(scene.layers, inputs, strict=False)):
            if not layer.visible or raw is None:
                ready.append(None)
                continue
            ready.append(self._prepare(i, layer, raw, (scene.width, scene.height), swapping))
        self._swap_faces(scene, ready)
        for i, (layer, image) in enumerate(zip(scene.layers, ready, strict=False)):
            if image is None:
                continue
            live = self._state(i, layer)
            image = self._decorate(live, layer, image, t, dt)
            mask = self._mask(live, layer, image)  # before the effect: it must see the person
            if layer.effect != "none":
                image = looks.effect(image, layer.effect, t, live.fx)
            if layer.motion != "still":
                layer, bounces = moving(
                    layer, image.shape[1] / canvas.shape[1], image.shape[0] / canvas.shape[0], t
                )
                if layer.bounce_tint and bounces:
                    image = _tinted(image, bounces)
            self._place(canvas, i, layer, image, mask)
        return overlays.draw(canvas, scene.title, scene.logo)

    # ── one layer ────────────────────────────────────────────────────────────

    def _prepare(
        self, i: int, layer: Layer, raw: Image, canvas: tuple[int, int], swapping: bool
    ) -> Image:
        """Turned, sized for where it will show, adjusted; faces found, beauty."""
        live = self._state(i, layer)
        a = layer.adjust
        image = _sized(looks.orient(raw, a), layer, canvas)
        image = looks.frame(image, a, live.fx)
        if not a.plain:
            image = looks.adjust(image, a)
        live.faces = []
        if layer.needs_faces or swapping:
            if live.finder is None:
                live.finder = faces.FaceFinder(mesh=True, smooth=0.45)
            live.faces = live.finder.find(image)
        if layer.beauty is not None and live.faces:
            if live.retoucher is None or live.retoucher.look != layer.beauty:
                live.retoucher = beauty_ops.Retoucher(layer.beauty, finder=live.finder)
            image = live.retoucher.apply(image, live.faces)
        return image

    def _decorate(self, live: _Live, layer: Layer, image: Image, t: float, dt: float) -> Image:
        """Stickers and reactions on every face found."""
        if not live.faces or not (layer.stickers or layer.custom or layer.reactions):
            return image
        image = image.copy()
        for face in live.faces:
            for sticker in layer.stickers:
                stickers.wear(image, face, sticker)
            for custom in layer.custom:
                if custom.path not in live.customs:
                    live.customs[custom.path] = stickers.load_custom(custom.path)
                art = live.customs[custom.path]
                if art is not None:
                    stickers.wear(image, face, stickers.Custom(art, custom.anchor, custom.size))
        if layer.reactions:
            if live.reactor is None or live.reactor.kinds != layer.reactions:
                live.reactor = stickers.Reactor(layer.reactions)
            image = live.reactor.step(image, live.faces[0], t, dt)
        return image

    def _swap_faces(self, scene: Scene, ready: list[Image | None]) -> None:
        """A layer set to replace a face gets the face of the first other layer that has one."""
        found = [
            self._state(j, other).faces if j < len(ready) and ready[j] is not None else []
            for j, other in enumerate(scene.layers)
        ]
        for i, layer in enumerate(scene.layers):
            image = ready[i] if i < len(ready) else None
            if not layer.replace_face or image is None:
                continue
            donor = next((j for j, got in enumerate(found) if j != i and got), None)
            if donor is None:
                continue
            live = self._state(i, layer)
            if live.replacer is None:
                live.replacer = faceswap.FaceReplacer(target=layer.face_target)
            donor_image = ready[donor]
            assert donor_image is not None
            ready[i] = live.replacer.apply(image, found[donor][0], donor_image, live.faces or None)

    def _mask(self, live: _Live, layer: Layer, image: Image) -> matting.Mask | None:
        if layer.cutout == "people":
            if live.matte is None:
                live.matte = matting.Matte(
                    "people", steady=0.4, work_size=288 if self.live else 512
                )
            live.frames += 1
            last = live.last_mask
            # live, the AI cut-out runs every other frame (the mask is smoothed
            # over frames anyway); a recording's render does every frame
            if self.live and last is not None and last.shape == image.shape[:2] and live.frames % 2:
                return last
            live.last_mask = live.matte.mask(image)
            return live.last_mask
        if layer.cutout == "green":
            return green_key(image, layer.key_colour, layer.key_range)
        return None

    def _place(
        self, canvas: Image, i: int, layer: Layer, image: Image, mask: matting.Mask | None
    ) -> None:
        """Lay *image* (already its shown size) on its spot."""
        ch, cw = canvas.shape[:2]
        h, w = image.shape[:2]
        x0 = round(layer.x * cw - w / 2)
        y0 = round(layer.y * ch - h / 2)
        self.placed[layer_id(i, layer)] = (x0 / cw, y0 / ch, (x0 + w) / cw, (y0 + h) / ch)
        _blit(canvas, image, mask, x0, y0, layer, self._state(i, layer))


def _sized(image: Image, layer: Layer, canvas: tuple[int, int]) -> Image:
    """*image* at the size it shows on the canvas: covering its box (fill),
    or fitted to its width."""
    cv = cv2()
    cw, ch = canvas
    box_w = max(2, round(cw * layer.size))
    if layer.fill:
        return _cover(image, box_w, max(2, round(ch * (layer.height or layer.size))))
    box_h = max(2, round(box_w * image.shape[0] / image.shape[1]))
    out: Image = cv.resize(image, (box_w, box_h), interpolation=cv.INTER_AREA)
    return out


def _wave(x: float) -> float:
    """A triangle wave: 0 -> 1 -> 0 as x goes 0 -> 1 -> 2."""
    x %= 2.0
    return x if x <= 1 else 2 - x


def moving(layer: Layer, w: float, h: float, t: float) -> tuple[Layer, int]:
    """*layer* moved to where its motion puts it at *t* seconds (w, h: its size
    as shares of the canvas); and, for bouncing, how many bounces so far."""
    import math

    s = max(0.05, layer.motion_speed)
    room_x, room_y = max(0.0, 1 - w), max(0.0, 1 - h)
    x, y, bounces = layer.x, layer.y, 0
    if layer.motion == "bounce":
        # different speeds across and down, so it doesn't retrace its path
        fx, fy = t * s * 0.13 / max(0.05, room_x), t * s * 0.17 / max(0.05, room_y)
        x, y = w / 2 + room_x * _wave(fx), h / 2 + room_y * _wave(fy)
        bounces = int(fx) + int(fy)
    elif layer.motion == "drift":
        x = 0.5 + room_x / 2 * math.sin(t * s * 0.31) * math.cos(t * s * 0.17)
        y = 0.5 + room_y / 2 * math.sin(t * s * 0.23 + 1.3)
    elif layer.motion == "orbit":
        x = 0.5 + room_x / 2 * math.cos(t * s * 0.6)
        y = 0.5 + room_y / 2 * math.sin(t * s * 0.6)
    elif layer.motion == "bob":
        y = layer.y + min(0.08, room_y / 2) * math.sin(t * s * 2.2)
    return replace_in(layer, x=x, y=y), bounces


def _tinted(image: Image, bounces: int) -> Image:
    """*image* washed with the colour of bounce number *bounces*."""
    colours = (
        (255, 80, 80),
        (80, 200, 255),
        (90, 255, 120),
        (255, 220, 60),
        (230, 90, 255),
        (255, 150, 40),
    )
    b, g, r = colours[bounces % len(colours)][::-1]
    tint = np.asarray([b, g, r], dtype=np.float32) / 255
    out = image.astype(np.float32) * (0.45 + 0.55 * tint)
    return np.rint(np.minimum(out, np.float32(255))).astype(np.uint8)


def green_key(image: Image, colour: str, tolerance: float) -> matting.Mask:
    """A green (or any colour) screen's mask: 1 where the picture is not that colour."""
    cv = cv2()
    hsv = cv.cvtColor(image, cv.COLOR_BGR2HSV).astype(np.float32)
    key = cv.cvtColor(np.asarray([[bgr(colour)]], dtype=np.uint8), cv.COLOR_BGR2HSV)[0, 0].astype(
        np.float32
    )
    dh = np.minimum(np.abs(hsv[:, :, 0] - key[0]), 180 - np.abs(hsv[:, :, 0] - key[0])) / 90
    ds = np.abs(hsv[:, :, 1] - key[1]) / 255
    dist = dh * 1.6 + ds * 0.4 + (hsv[:, :, 1] < 50).astype(np.float32)
    soft = (dist - tolerance * 0.5) / max(1e-3, tolerance * 0.5)
    mask: matting.Mask = np.minimum(np.maximum(soft, np.float32(0)), np.float32(1)).astype(
        np.float32
    )
    return cv.GaussianBlur(mask, (5, 5), 0)


def backdrop(width: int, height: int, colour: str) -> Image:
    """A canvas filled with *colour* (one row filled, then copied down: ten
    times quicker than filling every pixel, which matters at 4K)."""
    canvas = np.empty((height, width, 3), dtype=np.uint8)
    canvas[0] = bgr(colour)
    canvas[1:] = canvas[0]
    return canvas


def bgr(colour: str) -> tuple[int, int, int]:
    c = colour.lstrip("#")
    if len(c) != 6:
        return (0, 0, 0)
    return (int(c[4:6], 16), int(c[2:4], 16), int(c[0:2], 16))


def _cover(image: Image, w: int, h: int) -> Image:
    cv = cv2()
    ih, iw = image.shape[:2]
    k = max(w / iw, h / ih)
    nw, nh = max(w, round(iw * k)), max(h, round(ih * k))
    big = cv.resize(image, (nw, nh), interpolation=cv.INTER_AREA if k < 1 else cv.INTER_LINEAR)
    x, y = (nw - w) // 2, (nh - h) // 2
    out: Image = big[y : y + h, x : x + w]
    return out


def _blit(
    canvas: Image,
    image: Image,
    mask: matting.Mask | None,
    x0: int,
    y0: int,
    layer: Layer,
    live: _Live,
) -> None:
    """*image* (cut out by *mask*) onto *canvas* at x0, y0, as *layer* says:
    no mask - laid on at its opacity; a mask - its subject over what is
    under it ("scene"), or over its own background blurred ("blur")."""
    ch, cw = canvas.shape[:2]
    h, w = image.shape[:2]
    ax0, ay0 = max(0, x0), max(0, y0)
    ax1, ay1 = min(cw, x0 + w), min(ch, y0 + h)
    if ax1 <= ax0 or ay1 <= ay0:
        return
    part = image[ay0 - y0 : ay1 - y0, ax0 - x0 : ax1 - x0]
    under = canvas[ay0:ay1, ax0:ax1]
    o = layer.opacity
    if mask is None:
        canvas[ay0:ay1, ax0:ax1] = _mix(under, part, o)
        return
    m = mask[ay0 - y0 : ay1 - y0, ax0 - x0 : ax1 - x0]
    own_blur = layer.behind == "blur"
    back: Image = cv2().GaussianBlur(part, (0, 0), 18) if own_blur else under.copy()
    weight = m if own_blur else (m * o).astype(np.float32)
    if layer.match_scene > 0:
        if live.match is None or live.match.strength != layer.match_scene:
            live.match = harmonize.SceneMatch(strength=layer.match_scene)
        out = live.match.blend(part, weight, back)
    else:
        out = matting.composite(part, weight, back)
    canvas[ay0:ay1, ax0:ax1] = _mix(under, out, o) if own_blur and o < 1 else out


def _mix(under: Image, over: Image, opacity: float) -> Image:
    if opacity >= 0.999:
        return over
    mixed = under.astype(np.float32) * (1 - opacity) + over.astype(np.float32) * opacity
    return np.rint(mixed).astype(np.uint8)


def layer_from(values: dict[str, Any], source: sources.Spec, key: int = 0) -> Layer:
    """A :class:`Layer` from the page's plain settings (names.LAYER_DEFAULTS keys)."""
    from dataclasses import fields

    from core.webcam import names

    v: dict[str, Any] = {**names.LAYER_DEFAULTS, **values}
    adjust = looks.Adjust(**{f.name: v[f.name] for f in fields(looks.Adjust) if f.name in v})
    look = (
        beauty_ops.Look(
            smooth=float(v["smooth"]),
            tone=float(v["tone"]),
            eyes=float(v["eyes"]),
            teeth=float(v["teeth"]),
            glow=float(v["glow"]),
        )
        if v["beauty"]
        else None
    )
    return Layer(
        source=source,
        key=key,
        visible=bool(v["visible"]),
        adjust=adjust,
        effect=str(v["effect"]),
        beauty=look,
        stickers=tuple(v["stickers"]),
        reactions=tuple(v["reactions"]),
        custom=tuple(CustomSticker(str(p), str(a), float(s)) for p, a, s in v["custom"]),
        cutout=str(v["cutout"]),
        key_colour=str(v["key_colour"]),
        key_range=float(v["key_range"]),
        behind=str(v["behind"]),
        match_scene=float(v["match_scene"]),
        replace_face=bool(v["replace_face"]),
        face_target=(float(v["face_target"][0]), float(v["face_target"][1])),
        x=float(v["x"]),
        y=float(v["y"]),
        size=float(v["size"]),
        height=float(v["height"]),
        fill=bool(v["fill"]),
        opacity=float(v["opacity"]),
        motion=str(v["motion"]),
        motion_speed=float(v["motion_speed"]),
        bounce_tint=bool(v["bounce_tint"]),
    )
