"""
Webcam Studio's settings for one layer: its look, effect, face stickers,
beauty and face replacing, background cut-out, and where it sits (the Look,
Effects, Face, Background and Position tabs).

One set of settings serves whichever layer is chosen: :meth:`load` fills
them from that layer's plain settings (core/webcam/names.py LAYER_DEFAULTS
keys), :meth:`values` reads them back, *on_change* fires on every change a
person makes (never while :meth:`load` fills them in).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, NamedTuple

from PySide6.QtCore import Property, QObject, Slot

from core.i18n import Labels, t_or
from core.webcam import names
from gui.bridge import tidy
from gui.kit import dialogs
from gui.kit.var import BooleanVar, DoubleVar, StringVar, Var
from gui.kit.widgets import ColourBox

EFFECTS = Labels("webcam.effect", names.EFFECTS)
STICKERS = Labels("webcam.sticker", names.STICKERS)
REACTIONS = Labels("webcam.reaction", names.REACTIONS)
ANCHORS = Labels("webcam.anchor", names.ANCHOR_NAMES)
CUTOUTS = Labels("webcam.cutout", names.CUTOUT_NAMES)
BEHIND = Labels("webcam.behind", names.BEHIND_NAMES)
MOTIONS = Labels("webcam.motion", names.MOTION_NAMES)
ROTATIONS = Labels(
    "webcam.rotate",
    {"0": "Upright", "90": "Turned right", "180": "Upside down", "270": "Turned left"},
)


class Slide(NamedTuple):
    """One slider: setting, (label key, English), lowest, highest, step."""

    key: str
    label: tuple[str, str]
    lo: float
    hi: float
    step: float


#: the sliders on each tab
LOOK = (
    Slide("zoom", ("webcam.zoom", "Zoom:"), 1.0, 4.0, 0.05),
    Slide("pan_x", ("webcam.pan_x", "Look left / right:"), -1.0, 1.0, 0.05),
    Slide("pan_y", ("webcam.pan_y", "Look up / down:"), -1.0, 1.0, 0.05),
    Slide("brightness", ("webcam.brightness", "Brightness:"), -1.0, 1.0, 0.05),
    Slide("contrast", ("webcam.contrast", "Contrast:"), -1.0, 1.0, 0.05),
    Slide("saturation", ("webcam.saturation", "Colour strength:"), -1.0, 1.0, 0.05),
    Slide("warmth", ("webcam.warmth", "Warmth (cool - warm):"), -1.0, 1.0, 0.05),
    Slide("tint", ("webcam.tint", "Tint (green - magenta):"), -1.0, 1.0, 0.05),
    Slide("exposure", ("webcam.exposure", "Exposure:"), -1.0, 1.0, 0.05),
    Slide("sharpness", ("webcam.sharpness", "Sharpness:"), 0.0, 1.0, 0.05),
)
BEAUTY = (
    Slide("smooth", ("beauty.smooth", "Smooth skin:"), 0.0, 1.0, 0.05),
    Slide("tone", ("beauty.tone", "Even the tone:"), 0.0, 1.0, 0.05),
    Slide("eyes", ("beauty.eyes", "Brighten eyes:"), 0.0, 1.0, 0.05),
    Slide("teeth", ("beauty.teeth", "Whiten teeth:"), 0.0, 1.0, 0.05),
    Slide("glow", ("beauty.glow", "Soft glow:"), 0.0, 1.0, 0.05),
)
PLACE = (
    Slide("x", ("webcam.x", "Across (centre):"), 0.0, 1.0, 0.01),
    Slide("y", ("webcam.y", "Down (centre):"), 0.0, 1.0, 0.01),
    Slide("size", ("webcam.size", "Width:"), 0.05, 1.0, 0.01),
    Slide("height", ("webcam.height", "Height (0 = as the width):"), 0.0, 1.0, 0.01),
    Slide("opacity", ("webcam.opacity", "Opacity:"), 0.0, 1.0, 0.05),
)
CHECKS = {
    "mirror": ("webcam.mirror", "Mirror (as in a mirror)"),
    "flip": ("webcam.flip", "Upside down"),
    "follow_face": ("webcam.follow_face", "Keep my face centred (auto-framing)"),
    "low_light": ("webcam.low_light", "Low-light boost"),
    "beauty": ("webcam.beauty_on", "Beauty on"),
    "replace_face": ("webcam.replace_face", "Replace a face in this layer with the camera's face"),
    "fill": ("webcam.fill", "Fill its area (crop to fit)"),
    "visible": ("webcam.visible", "Show this layer"),
    "bounce_tint": ("webcam.bounce_tint", "Change colour at every bounce"),
}
#: the drop-downs: setting -> its choices
COMBOS: dict[str, Labels[str]] = {
    "rotate": ROTATIONS,
    "cutout": CUTOUTS,
    "behind": BEHIND,
    "motion": MOTIONS,
    "effect": EFFECTS,
}


def _sliders(table: tuple[Slide, ...]) -> list[dict[str, object]]:
    return [
        {"key": s.key, "text": tidy(t_or(*s.label)), "lo": s.lo, "hi": s.hi, "step": s.step}
        for s in table
    ]


def _choices(labels: Labels[str]) -> list[dict[str, str]]:
    return [{"value": code, "text": tidy(text)} for code, text in labels.items()]


class LayerEditor(QObject):
    """The chosen layer's settings (see the module's docstring); QML:
    ``page.parts.editor``, ``editor.flag("mirror")``, ``editor.num("zoom")``..."""

    page_part = True

    def __init__(self, on_change: Callable[[], object], pick_face: Callable[[], object]) -> None:
        super().__init__()
        self._on_change = on_change
        self._pick_face = pick_face
        self._loading = True  # quiet while the settings are made
        self.flags: dict[str, BooleanVar] = {}
        self.nums: dict[str, DoubleVar] = {}
        self.texts: dict[str, StringVar] = {}
        self.sticker_vars = {k: BooleanVar(False) for k in names.STICKERS}
        self.reaction_vars = {k: BooleanVar(False) for k in names.REACTIONS}
        self.custom_path = StringVar()
        self.custom_anchor = StringVar(ANCHORS["forehead"])
        self.custom_size = DoubleVar(2.0)
        self.face_target = (0.5, 0.4)
        for key, default in names.LAYER_DEFAULTS.items():
            if key == "rotate":
                self.texts[key] = StringVar("0")
            elif isinstance(default, bool):
                self.flags[key] = BooleanVar(default)
            elif isinstance(default, (int, float)):
                self.nums[key] = DoubleVar(float(default))
            elif isinstance(default, str):
                self.texts[key] = StringVar(default)
        self.key_colour = ColourBox(str(self.texts["key_colour"].get()), on_change=self._keyed)
        every: list[Var[Any]] = [
            *self.flags.values(),
            *self.nums.values(),
            *self.texts.values(),
            *self.sticker_vars.values(),
            *self.reaction_vars.values(),
            self.custom_path,
            self.custom_anchor,
            self.custom_size,
        ]
        for var in every:
            var.trace_add("write", self._changed)
        self._loading = False

    def _changed(self, *_: object) -> None:
        if not self._loading:
            self._on_change()

    def _keyed(self, colour: str) -> None:
        self.texts["key_colour"].set(colour)

    # what the QML binds to ─────────────────────────────────────────────────
    @Slot(str, result=QObject)
    def flag(self, key: str) -> QObject:
        return self.flags[key]

    @Slot(str, result=QObject)
    def num(self, key: str) -> QObject:
        return self.nums[key]

    @Slot(str, result=QObject)
    def text(self, key: str) -> QObject:
        return self.texts[key]

    @Slot(str, result=QObject)
    def sticker(self, code: str) -> QObject:
        return self.sticker_vars[code]

    @Slot(str, result=QObject)
    def reaction(self, code: str) -> QObject:
        return self.reaction_vars[code]

    @Slot(str, result=str)
    def checkText(self, key: str) -> str:
        return tidy(t_or(*CHECKS[key]))

    @Slot(str, result="QVariantList")
    def choices(self, key: str) -> list[dict[str, str]]:
        return _choices(COMBOS[key])

    def _g_look(self) -> list[dict[str, object]]:
        return _sliders(LOOK)

    def _g_beauty(self) -> list[dict[str, object]]:
        return _sliders(BEAUTY)

    def _g_place(self) -> list[dict[str, object]]:
        return _sliders(PLACE)

    def _g_stickers(self) -> list[dict[str, str]]:
        return _choices(STICKERS)

    def _g_reactions(self) -> list[dict[str, str]]:
        return _choices(REACTIONS)

    def _g_anchors(self) -> list[str]:
        return list(ANCHORS.values())

    def _g_key(self) -> QObject:
        return self.key_colour

    def _g_custom(self) -> QObject:
        return self.custom_path

    def _g_anchor(self) -> QObject:
        return self.custom_anchor

    def _g_custom_size(self) -> QObject:
        return self.custom_size

    lookSliders = Property("QVariantList", _g_look, constant=True)  # type: ignore[assignment]
    beautySliders = Property("QVariantList", _g_beauty, constant=True)  # type: ignore[assignment]
    placeSliders = Property("QVariantList", _g_place, constant=True)  # type: ignore[assignment]
    stickerChoices = Property("QVariantList", _g_stickers, constant=True)  # type: ignore[assignment]
    reactionChoices = Property("QVariantList", _g_reactions, constant=True)  # type: ignore[assignment]
    anchorChoices = Property("QVariantList", _g_anchors, constant=True)  # type: ignore[assignment]
    keyColour = Property(QObject, _g_key, constant=True)  # type: ignore[assignment]
    customPath = Property(QObject, _g_custom, constant=True)  # type: ignore[assignment]
    customAnchor = Property(QObject, _g_anchor, constant=True)  # type: ignore[assignment]
    customSize = Property(QObject, _g_custom_size, constant=True)  # type: ignore[assignment]

    @Slot()
    def browse_sticker(self) -> None:
        path = dialogs.ask_open("image", title=t_or("webcam.my_sticker", "My own sticker (a PNG):"))
        if path:
            self.custom_path.set(path)

    @Slot()
    def pick_face(self) -> None:
        self._pick_face()

    # ── values ───────────────────────────────────────────────────────────────

    @Slot()
    def reset_look(self) -> None:
        self._loading = True
        for key in ("zoom", "pan_x", "pan_y", "brightness", "contrast", "saturation"):
            self.nums[key].set(1.0 if key == "zoom" else 0.0)
        for key in ("warmth", "tint", "exposure", "sharpness"):
            self.nums[key].set(0.0)
        for key in ("mirror", "flip", "follow_face", "low_light"):
            self.flags[key].set(False)
        self.texts["rotate"].set("0")
        self._loading = False
        self._on_change()

    def load(self, values: dict[str, Any]) -> None:
        """Show a layer's settings."""
        self._loading = True
        try:
            v: dict[str, Any] = {**names.LAYER_DEFAULTS, **values}
            for key, flag in self.flags.items():
                flag.set(bool(v[key]))
            for key, num in self.nums.items():
                num.set(float(v[key]))
            for key, text in self.texts.items():
                text.set(str(int(v[key])) if key == "rotate" else str(v[key]))
            for code, var in self.sticker_vars.items():
                var.set(code in v["stickers"])
            for code, var in self.reaction_vars.items():
                var.set(code in v["reactions"])
            custom = list(v["custom"])
            self.custom_path.set(custom[0][0] if custom else "")
            self.custom_anchor.set(ANCHORS[custom[0][1]] if custom else ANCHORS["forehead"])
            self.custom_size.set(float(custom[0][2]) if custom else 2.0)
            self.face_target = tuple(v["face_target"])  # type: ignore[assignment]
            self.key_colour.set(str(v["key_colour"]))
        finally:
            self._loading = False

    def values(self) -> dict[str, Any]:
        """The shown layer's settings."""
        out: dict[str, Any] = {k: bool(v.get()) for k, v in self.flags.items()}
        out |= {k: float(v.get()) for k, v in self.nums.items()}
        out |= {k: v.get() for k, v in self.texts.items()}
        out["rotate"] = int(self.texts["rotate"].get() or 0)
        out["stickers"] = tuple(k for k, v in self.sticker_vars.items() if v.get())
        out["reactions"] = tuple(k for k, v in self.reaction_vars.items() if v.get())
        path = self.custom_path.get().strip()
        out["custom"] = (
            (
                (
                    path,
                    ANCHORS.code_of(self.custom_anchor.get(), "forehead"),
                    float(self.custom_size.get()),
                ),
            )
            if path
            else ()
        )
        out["face_target"] = self.face_target
        return out
