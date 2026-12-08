"""
core/webcam/stack.py - Webcam Studio's layers as the page keeps them: a stack,
bottom first (as the scene draws them), each layer with what it shows (a
camera, videos, a picture or nothing), its look and a key that stays with it
when the layers change order.

Plain values only (no window code, no Vision pack): the page shows the stack and edits
the chosen layer; :func:`scene_of` makes the studio's scene from it.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, Final, cast

from core.webcam import names

if TYPE_CHECKING:
    from core.webcam import compose, devices, overlays

KINDS: Final = ("camera", "video", "picture", "off")
MOST_LAYERS: Final = 4  # more would make the preview too slow to follow a face
Box = tuple[float, float, float, float]  # left, top, right, bottom: shares of the picture


@dataclass(frozen=True)
class SourceChoice:
    """What a layer shows, as chosen: a camera (by its name, at a size and
    speed), videos one after another (looping or not), a picture, or nothing."""

    kind: str = "off"  # KINDS
    camera: str = ""  # the camera's name (devices.Camera.label)
    size: str = "1280x720"
    fps: int = 30
    paths: tuple[str, ...] = ()
    loop: bool = True

    @property
    def files(self) -> tuple[str, ...]:
        """The files it shows (none for a camera or nothing)."""
        return self.paths if self.kind in ("video", "picture") else ()


@dataclass
class Layer:
    key: int  # who it is, whatever its place
    source: SourceChoice = field(default_factory=SourceChoice)
    look: dict[str, Any] = field(default_factory=lambda: dict(names.LAYER_DEFAULTS))
    restart: int = 0  # a new number starts its video again from the beginning

    @property
    def shown(self) -> bool:
        """Drawn: not hidden, and showing something."""
        return bool(self.look.get("visible", True)) and self.source.kind != "off"


def describe(source: SourceChoice) -> tuple[str, str]:
    """What a layer shows, in two parts for the page to word: a kind -
    "camera", "video", "videos", "picture" or "off" - and its detail (the
    camera's or file's name, how many videos; "" when none is chosen yet)."""
    if source.kind == "camera":
        return "camera", source.camera
    if source.kind == "video" and len(source.paths) > 1:
        return "videos", str(len(source.paths))
    if source.kind in ("video", "picture"):
        return source.kind, os.path.basename(source.paths[0]) if source.paths else ""
    return "off", ""


def short(text: str, most: int = 34) -> str:
    """*text* cut to *most* characters, keeping its end (a file's type)."""
    if len(text) <= most:
        return text
    keep = most - 1
    return text[: keep - keep // 3] + "…" + text[-(keep // 3) :]


class Stack:
    """The layers, bottom first, and which one the settings edit."""

    def __init__(self, layers: Sequence[Layer] | None = None) -> None:
        self.layers: list[Layer] = (
            list(layers)
            if layers
            else [Layer(1, SourceChoice("camera")), Layer(2, SourceChoice("off"))]
        )
        self.chosen = self.layers[0].key

    # ── finding ──────────────────────────────────────────────────────────────

    def get(self, key: int) -> Layer:
        return next(layer for layer in self.layers if layer.key == key)

    def place(self, key: int) -> int:
        """The layer's place, counted from the back (0)."""
        return next(i for i, layer in enumerate(self.layers) if layer.key == key)

    @property
    def selected(self) -> Layer:
        return self.get(self.chosen)

    def front_first(self) -> list[Layer]:
        """The layers as the stack shows them: the one in front at the top."""
        return list(reversed(self.layers))

    def where(self, key: int) -> str:
        """Where a layer is: "front", "back", "only" or "middle"."""
        if len(self.layers) == 1:
            return "only"
        place = self.place(key)
        if place == len(self.layers) - 1:
            return "front"
        return "back" if place == 0 else "middle"

    # ── changing ─────────────────────────────────────────────────────────────

    def select(self, key: int) -> None:
        self.chosen = self.get(key).key

    def can_move(self, key: int, step: int) -> bool:
        return 0 <= self.place(key) + step < len(self.layers)

    def move(self, key: int, step: int) -> bool:
        """Move a layer *step* places towards the front (negative: the back);
        False when it can't go further."""
        if not self.can_move(key, step):
            return False
        i = self.place(key)
        layer = self.layers.pop(i)
        self.layers.insert(i + step, layer)
        return True

    def toggle(self, key: int) -> bool:
        """Hide a shown layer or show a hidden one; whether it shows now."""
        look = self.get(key).look
        look["visible"] = not bool(look.get("visible", True))
        return bool(look["visible"])

    def add(self) -> Layer | None:
        """A new empty layer in front of the others (chosen); None at MOST_LAYERS."""
        if len(self.layers) >= MOST_LAYERS:
            return None
        layer = Layer(max(layer.key for layer in self.layers) + 1)
        layer.look.update(x=0.5, y=0.5, size=0.4, height=0.4, fill=False)
        self.layers.append(layer)
        self.chosen = layer.key
        return layer

    def remove(self, key: int) -> bool:
        """Take a layer away (never the last one); the one under it is chosen."""
        if len(self.layers) <= 1:
            return False
        i = self.place(key)
        del self.layers[i]
        if self.chosen == key:
            self.chosen = self.layers[max(0, i - 1)].key
        return True

    def lay_out(self, spots: Sequence[tuple[float, float, float, float, bool]]) -> None:
        """Put the back layers on *spots* (names.LAYOUTS), the backmost first;
        layers past the spots stay where they are."""
        for layer, (x, y, size, height, fill) in zip(self.layers, spots, strict=False):
            layer.look.update(x=x, y=y, size=size, height=height, fill=fill)

    def for_file(self, path: str, camera_works: bool) -> Layer:
        """The layer a file dropped on the page goes to: the backmost one not
        already showing a working camera or files - else the one in front."""
        for layer in self.layers:
            busy = (layer.source.kind == "camera" and camera_works) or layer.source.files
            if not busy:
                return layer
        return self.layers[-1]

    # ── keeping ──────────────────────────────────────────────────────────────

    def state(self) -> dict[str, Any]:
        """Everything about the layers, as JSON-friendly values."""
        return {
            "chosen": self.place(self.chosen),
            "layers": [
                {
                    "source": {**vars(layer.source), "paths": list(layer.source.paths)},
                    "look": _plain(layer.look),
                }
                for layer in self.layers
            ],
        }

    @classmethod
    def from_state(cls, state: Mapping[str, Any]) -> Stack:
        """The stack *state* (from :meth:`state`) describes; a part it can't
        read is left as new."""
        made: list[Layer] = []
        found: object = state.get("layers", ())
        rows = cast("list[object]", found)[:MOST_LAYERS] if isinstance(found, list) else []
        for n, row in enumerate(rows, start=1):
            raw = _mapping(row)
            if raw:
                made.append(Layer(n, _source(_mapping(raw.get("source"))), _look(raw.get("look"))))
        stack = cls(made or None)
        chosen = state.get("chosen", 0)
        if isinstance(chosen, int) and 0 <= chosen < len(stack.layers):
            stack.chosen = stack.layers[chosen].key
        return stack


def _plain(look: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in look.items():
        if key == "custom":
            out[key] = [list(c) for c in value]
        elif isinstance(value, tuple):
            out[key] = list(cast("tuple[Any, ...]", value))
        else:
            out[key] = value
    return out


def _mapping(raw: object) -> Mapping[str, Any]:
    return cast("Mapping[str, Any]", raw) if isinstance(raw, Mapping) else {}


def _source(raw: Mapping[str, Any]) -> SourceChoice:
    base = SourceChoice()
    paths: list[object] = list(raw.get("paths", ()) or ())
    kind = str(raw.get("kind", base.kind))
    return SourceChoice(
        kind=kind if kind in KINDS else base.kind,
        camera=str(raw.get("camera", "")),
        size=str(raw.get("size", base.size)),
        fps=int(raw.get("fps", base.fps) or base.fps),
        paths=tuple(str(p) for p in paths if p),
        loop=bool(raw.get("loop", True)),
    )


def _look(found: object) -> dict[str, Any]:
    look: dict[str, Any] = dict(names.LAYER_DEFAULTS)
    raw = _mapping(found)
    for key, default in names.LAYER_DEFAULTS.items():
        if key not in raw:
            continue
        value: Any = raw[key]
        if key == "custom":
            customs: list[list[Any]] = [list(c) for c in value]
            look[key] = tuple((str(c[0]), str(c[1]), float(c[2])) for c in customs if len(c) == 3)
        elif isinstance(default, tuple):
            look[key] = tuple(value)
        elif isinstance(default, bool):
            look[key] = bool(value)
        elif isinstance(default, (int, float)):
            look[key] = type(default)(value)
        else:
            look[key] = str(value)
    return look


# ── where layers are on the preview ──────────────────────────────────────────


def fitted(box_w: int, box_h: int, w: int, h: int) -> tuple[float, float, float, float]:
    """Where a *w* x *h* picture shows when fitted, centred, in a box:
    (left, top, width, height) in the box's pixels."""
    if w <= 0 or h <= 0:
        return 0.0, 0.0, float(box_w), float(box_h)
    k = min(box_w / w, box_h / h)
    sw, sh = w * k, h * k
    return (box_w - sw) / 2, (box_h - sh) / 2, sw, sh


def estimated_box(look: Mapping[str, Any]) -> Box:
    """Where a layer's settings put it (before it has been drawn)."""
    size = float(look.get("size", 1.0))
    height = float(look.get("height", 0.0)) or size
    x, y = float(look.get("x", 0.5)), float(look.get("y", 0.5))
    return x - size / 2, y - height / 2, x + size / 2, y + height / 2


def hit(stack: Stack, boxes: Mapping[int, Box], x: float, y: float) -> int | None:
    """The key of the layer in front at (*x*, *y*) (shares of the picture):
    the frontmost shown layer whose box holds the point; None for none."""
    for layer in stack.front_first():
        if not layer.shown:
            continue
        left, top, right, bottom = boxes.get(layer.key) or estimated_box(layer.look)
        if left <= x <= right and top <= y <= bottom:
            return layer.key
    return None


# ── the scene ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Canvas:
    """The whole video: its size and speed, title and logo."""

    width: int = 1280
    height: int = 720
    fps: int = 30
    title: overlays.Title | None = None
    logo: overlays.Logo | None = None


def camera_named(cameras: Sequence[devices.Camera], name: str) -> devices.Camera | None:
    """The camera called *name*; the first one found when there's none by that name."""
    return next((c for c in cameras if c.label == name), cameras[0] if cameras else None)


def spec_of(layer: Layer, cameras: Sequence[devices.Camera]) -> Any:
    """A layer's sources.Spec (needs the Vision pack's numpy)."""
    from core.webcam import sources

    s = layer.source
    w, _x, h = s.size.partition("x")
    return sources.Spec(
        kind=s.kind if s.kind != "off" else "picture",
        camera=camera_named(cameras, s.camera) if s.kind == "camera" else None,
        width=int(w or 1280),
        height=int(h or 720),
        fps=int(s.fps or 30),
        paths=s.files,
        loop=s.loop,
        restart=layer.restart,
    )


def scene_of(
    stack: Stack,
    cameras: Sequence[devices.Camera],
    canvas: Canvas,
    make: Callable[[dict[str, Any], Any, int], compose.Layer] | None = None,
) -> compose.Scene:
    """The studio's scene: every layer, bottom first, with its key."""
    from core.webcam import compose

    build = make or compose.layer_from
    layers = tuple(
        build({**layer.look, "visible": layer.shown}, spec_of(layer, cameras), layer.key)
        for layer in stack.layers
    )
    extra: dict[str, Any] = {}
    if canvas.title is not None:
        extra["title"] = canvas.title
    if canvas.logo is not None:
        extra["logo"] = canvas.logo
    return compose.Scene(canvas.width, canvas.height, canvas.fps, layers, "#000000", **extra)


def with_source(layer: Layer, **changes: Any) -> SourceChoice:
    """*layer*'s source with *changes*."""
    return replace(layer.source, **changes)
