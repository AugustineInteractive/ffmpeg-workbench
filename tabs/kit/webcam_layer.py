"""
tabs/kit/webcam_layer.py - Webcam Studio's settings for one layer (the page,
tabs/social/webcam.py, has two): its look, effect, face stickers, beauty and
face replacing, background cut-out, and where it sits.

One set of controls serves whichever layer is chosen: :meth:`load` fills
them from that layer's plain settings (core/webcam/names.py LAYER_DEFAULTS
keys), :meth:`values` reads them back, *on_change* fires on every change.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import Any, NamedTuple

from core.i18n import Labels, t_or
from core.scaling import px
from core.webcam import names
from tabs.kit import dialogs
from tabs.kit.widgets import ColourButton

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


class _Slider(NamedTuple):
    """One row of _LOOK: setting, (label key, English), lowest, highest, step."""

    key: str
    label: tuple[str, str]
    lo: float
    hi: float
    step: float


#: (key, label, low, high, step) of the sliders on each page
_LOOK = (
    _Slider("zoom", ("webcam.zoom", "Zoom:"), 1.0, 4.0, 0.05),
    _Slider("pan_x", ("webcam.pan_x", "Look left / right:"), -1.0, 1.0, 0.05),
    _Slider("pan_y", ("webcam.pan_y", "Look up / down:"), -1.0, 1.0, 0.05),
    _Slider("brightness", ("webcam.brightness", "Brightness:"), -1.0, 1.0, 0.05),
    _Slider("contrast", ("webcam.contrast", "Contrast:"), -1.0, 1.0, 0.05),
    _Slider("saturation", ("webcam.saturation", "Colour strength:"), -1.0, 1.0, 0.05),
    _Slider("warmth", ("webcam.warmth", "Warmth (cool - warm):"), -1.0, 1.0, 0.05),
    _Slider("tint", ("webcam.tint", "Tint (green - magenta):"), -1.0, 1.0, 0.05),
    _Slider("exposure", ("webcam.exposure", "Exposure:"), -1.0, 1.0, 0.05),
    _Slider("sharpness", ("webcam.sharpness", "Sharpness:"), 0.0, 1.0, 0.05),
)
_BEAUTY = (
    _Slider("smooth", ("beauty.smooth", "Smooth skin:"), 0.0, 1.0, 0.05),
    _Slider("tone", ("beauty.tone", "Even the tone:"), 0.0, 1.0, 0.05),
    _Slider("eyes", ("beauty.eyes", "Brighten eyes:"), 0.0, 1.0, 0.05),
    _Slider("teeth", ("beauty.teeth", "Whiten teeth:"), 0.0, 1.0, 0.05),
    _Slider("glow", ("beauty.glow", "Soft glow:"), 0.0, 1.0, 0.05),
)
_PLACE = (
    _Slider("x", ("webcam.x", "Across (centre):"), 0.0, 1.0, 0.01),
    _Slider("y", ("webcam.y", "Down (centre):"), 0.0, 1.0, 0.01),
    _Slider("size", ("webcam.size", t_or("webcam_layer.width", "Width:")), 0.05, 1.0, 0.01),
    _Slider("height", ("webcam.height", "Height (0 = as the width):"), 0.0, 1.0, 0.01),
    _Slider("opacity", ("webcam.opacity", "Opacity:"), 0.0, 1.0, 0.05),
)
_CHECKS = {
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


class LayerEditor:
    def __init__(
        self,
        notebook: ttk.Notebook,
        on_change: Callable[[], object],
        pick_face: Callable[[], object],
    ) -> None:
        self._on_change = on_change
        self._pick_face = pick_face
        self._loading = True  # quiet while the controls are made
        self.flags: dict[str, tk.BooleanVar] = {}
        self.nums: dict[str, tk.DoubleVar] = {}
        self.texts: dict[str, tk.StringVar] = {}
        self.sticker_vars = {k: tk.BooleanVar() for k in names.STICKERS}
        self.reaction_vars = {k: tk.BooleanVar() for k in names.REACTIONS}
        self.custom_path = tk.StringVar()
        self.custom_anchor = tk.StringVar(value=ANCHORS["forehead"])
        self.custom_size = tk.DoubleVar(value=2.0)
        self.face_target = (0.5, 0.4)
        for key, default in names.LAYER_DEFAULTS.items():
            if key == "rotate":
                self.texts[key] = tk.StringVar(value="0")
            elif isinstance(default, bool):
                self.flags[key] = tk.BooleanVar(value=default)
            elif isinstance(default, (int, float)):
                self.nums[key] = tk.DoubleVar(value=float(default))
            elif isinstance(default, str):
                self.texts[key] = tk.StringVar(value=default)
        every: list[tk.Variable] = [
            *self.flags.values(),
            *self.nums.values(),
            *self.texts.values(),
            *self.sticker_vars.values(),
            *self.reaction_vars.values(),
            self.custom_path,
            self.custom_size,
        ]
        for var in every:
            var.trace_add("write", self._changed)
        self._build_look(self._page(notebook, ("webcam.tab_look", "Look")))
        self._build_effects(self._page(notebook, ("webcam.tab_effects", "Effects")))
        self._build_face(self._page(notebook, ("webcam.tab_face", "Face")))
        self._build_background(self._page(notebook, ("webcam.tab_background", "Background")))
        self._build_place(self._page(notebook, ("webcam.tab_position", "Position")))
        self._loading = False

    @staticmethod
    def _page(notebook: ttk.Notebook, title: tuple[str, str]) -> tk.Frame:
        page = tk.Frame(notebook, padx=px(8), pady=px(6))
        notebook.add(page, text=t_or(*title))
        return page

    def _changed(self, *_: object) -> None:
        if not self._loading:
            self._on_change()

    # ── widgets ──────────────────────────────────────────────────────────────

    def _slider(
        self,
        box: tk.Misc,
        row: int,
        key: str,
        label: tuple[str, str],
        lo: float,
        hi: float,
        step: float,
    ) -> None:
        tk.Label(box, text=t_or(*label), anchor="w").grid(row=row, column=0, sticky="w")
        tk.Scale(
            box, variable=self.nums[key], from_=lo, to=hi, resolution=step, orient="horizontal",
            length=px(200), showvalue=False,
        ).grid(row=row, column=1, sticky="w")  # fmt: skip

    def _check(self, box: tk.Misc, row: int, key: str, column: int = 0) -> None:
        tk.Checkbutton(box, text=t_or(*_CHECKS[key]), variable=self.flags[key], anchor="w").grid(
            row=row, column=column, columnspan=2, sticky="w"
        )

    def _combo(
        self,
        box: tk.Misc,
        row: int,
        label: tuple[str, str],
        key: str,
        labels: Labels[str],
        width: int = 30,
    ) -> None:
        tk.Label(box, text=t_or(*label), anchor="w").grid(row=row, column=0, sticky="w")
        var = self.texts[key]
        shown = tk.StringVar(value=labels[var.get()])
        box_ = ttk.Combobox(
            box, textvariable=shown, values=list(labels.values()), state="readonly", width=width
        )
        box_.grid(row=row, column=1, sticky="w", pady=px(1))
        box_.bind("<<ComboboxSelected>>", lambda _e: var.set(labels.code_of(shown.get(), "")))

        def follow(*_: object) -> None:
            shown.set(labels.get(var.get(), shown.get()))

        var.trace_add("write", follow)

    def _build_look(self, page: tk.Frame) -> None:
        for row, key in enumerate(("mirror", "follow_face", "low_light", "flip")):
            self._check(page, row, key)
        self._combo(page, 4, ("webcam.rotate_label", "Turn:"), "rotate", ROTATIONS, 18)
        for row, (key, label, lo, hi, step) in enumerate(_LOOK, start=5):
            self._slider(page, row, key, label, lo, hi, step)
        tk.Button(
            page,
            text=t_or("webcam.reset_look", "Reset the look"),
            relief="flat",
            command=self.reset_look,
        ).grid(row=len(_LOOK) + 5, column=0, sticky="w", pady=px(4))

    def _build_effects(self, page: tk.Frame) -> None:
        tk.Label(
            page, text=t_or("webcam.effects_hint", "One live effect on this layer:"), anchor="w"
        ).pack(anchor="w")
        frame = tk.Frame(page)
        frame.pack(fill="both", expand=True)
        for i, (code, label) in enumerate(EFFECTS.items()):
            tk.Radiobutton(
                frame, text=label, value=code, variable=self.texts["effect"], anchor="w"
            ).grid(row=i % 12, column=i // 12, sticky="w", padx=px(4))

    def _build_face(self, page: tk.Frame) -> None:
        tk.Label(
            page,
            text=t_or("webcam.stickers", "Stickers (they follow every face):"),
            font=("TkDefaultFont", 9, "bold"),
        ).grid(row=0, column=0, columnspan=4, sticky="w")
        for i, (code, label) in enumerate(STICKERS.items()):
            tk.Checkbutton(page, text=label, variable=self.sticker_vars[code], anchor="w").grid(
                row=1 + i // 3, column=i % 3, sticky="w"
            )
        row = 2 + len(STICKERS) // 3
        tk.Label(
            page, text=t_or("webcam.reactions", "Reactions:"), font=("TkDefaultFont", 9, "bold")
        ).grid(row=row, column=0, columnspan=3, sticky="w", pady=px(4, 0))
        for i, (code, label) in enumerate(REACTIONS.items()):
            tk.Checkbutton(page, text=label, variable=self.reaction_vars[code], anchor="w").grid(
                row=row + 1 + i // 2, column=i % 2 * 1, sticky="w"
            )
        row += 2 + len(REACTIONS) // 2
        self._build_custom(page, row)
        self._build_beauty(page, row + 3)

    def _build_custom(self, page: tk.Frame, row: int) -> None:
        tk.Label(page, text=t_or("webcam.my_sticker", "My own sticker (a PNG):"), anchor="w").grid(
            row=row, column=0, sticky="w", pady=px(4, 0)
        )
        line = tk.Frame(page)
        line.grid(row=row + 1, column=0, columnspan=3, sticky="w")
        tk.Entry(line, textvariable=self.custom_path, width=28).pack(side="left")
        tk.Button(line, text="…", relief="flat", command=self._browse_sticker).pack(side="left")
        anchor = ttk.Combobox(
            line,
            textvariable=self.custom_anchor,
            values=list(ANCHORS.values()),
            state="readonly",
            width=14,
        )
        anchor.pack(side="left", padx=px(4))
        anchor.bind("<<ComboboxSelected>>", self._changed)
        tk.Scale(
            line,
            variable=self.custom_size,
            from_=0.5,
            to=6,
            resolution=0.1,
            orient="horizontal",
            length=px(90),
            showvalue=False,
        ).pack(side="left")

    def _browse_sticker(self) -> None:
        path = dialogs.askopenfilename(
            filetypes=[(t_or("webcam.pictures", "Pictures"), "*.png *.webp *.jpg *.jpeg")]
        )
        if path:
            self.custom_path.set(path)

    def _build_beauty(self, page: tk.Frame, row: int) -> None:
        self._check(page, row, "beauty")
        for i, (key, label, lo, hi, step) in enumerate(_BEAUTY, start=row + 1):
            self._slider(page, i, key, label, lo, hi, step)
        row += len(_BEAUTY) + 1
        self._check(page, row, "replace_face")
        tk.Button(
            page,
            text=t_or("webcam.pick_face", "👆 Choose the face (click it in the preview)"),
            relief="flat",
            command=self._pick_face,
        ).grid(row=row + 1, column=0, columnspan=3, sticky="w")

    def _build_background(self, page: tk.Frame) -> None:
        self._combo(page, 0, ("webcam.take_out", "Take out:"), "cutout", CUTOUTS, 40)
        tk.Label(page, text=t_or("webcam.screen_colour", "Screen colour:"), anchor="w").grid(
            row=1, column=0, sticky="w"
        )
        self.key_button = ColourButton(
            page,
            self.texts["key_colour"].get(),
            show_hex=True,
            width=9,
            on_change=self.texts["key_colour"].set,
        )
        self.key_button.grid(row=1, column=1, sticky="w")
        self._slider(
            page, 2, "key_range", ("webcam.key_range", "How much of that colour:"), 0.05, 1.0, 0.05
        )
        self._combo(page, 3, ("webcam.behind", "Behind you:"), "behind", BEHIND, 30)
        self._slider(
            page,
            4,
            "match_scene",
            ("webcam.match_scene", "Match the scene's light (0 = off):"),
            0.0,
            1.0,
            0.05,
        )
        tk.Label(
            page,
            text=t_or("webcam.match_hint", "Lights and colours you like the layer underneath, so you look as if you were there."),
            anchor="w", justify="left", wraplength=px(320), fg="#888888",
        ).grid(row=5, column=0, columnspan=2, sticky="w")  # fmt: skip

    def _build_place(self, page: tk.Frame) -> None:
        self._check(page, 0, "visible")
        self._check(page, 1, "fill")
        for row, (key, label, lo, hi, step) in enumerate(_PLACE, start=2):
            self._slider(page, row, key, label, lo, hi, step)
        row = len(_PLACE) + 2
        self._combo(page, row, ("webcam.motion_label", "Moves:"), "motion", MOTIONS, 36)
        self._slider(
            page, row + 1, "motion_speed", ("webcam.motion_speed", "Speed:"), 0.1, 4.0, 0.1
        )
        self._check(page, row + 2, "bounce_tint")
        tk.Label(
            page,
            text=t_or(
                "webcam.motion_hint", "Make the layer smaller (Width) so it has room to move."
            ),
            fg="#888888",
        ).grid(row=row + 3, column=0, columnspan=2, sticky="w")

    # ── values ───────────────────────────────────────────────────────────────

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
            self.key_button.set(str(v["key_colour"]))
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
