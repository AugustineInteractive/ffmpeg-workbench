"""WebM Maker: the output resolution - the source's, or a width and height (each a
slider and a box, kept to the source's shape when locked) with quick presets."""

from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable

from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.tktyped import on_write
from tabs.social.webm_maker.advanced import section
from tabs.social.webm_maker.shared import Loaded, snap_even

_PRESETS = [
    ("8K", 7680, 4320),
    ("4K", 3840, 2160),
    ("1440p", 2560, 1440),
    ("1080p", 1920, 1080),
    ("720p", 1280, 720),
    ("480p", 854, 480),
    ("360p", 640, 360),
]


def _digits_or_empty(proposed: str) -> bool:
    """Tk validatecommand: accept empty or all-digit input only."""
    return proposed == "" or proposed.isdigit()


class _Side:
    """One side (width or height): its value (what the encoder gets), the box's
    text (synced on Return / leaving the box, so typing doesn't fight the slider)
    and their widgets."""

    def __init__(self, value: int) -> None:
        self.var = tk.IntVar(value=value)
        self.typed = tk.StringVar(value=str(value))
        self.slider: tk.Scale
        self.entry: tk.Entry


class ResolutionBox:
    """Starts on the source's resolution (everything else greyed)."""

    def __init__(self, right: tk.Misc, loaded: Loaded) -> None:
        self._loaded = loaded
        self._updating = False  # no slider feedback loops
        box = section(right, "webm_maker.output_resolution_section")
        self.use_source = tk.BooleanVar(value=True)
        tk.Checkbutton(
            box,
            text=t("webm_maker.use_source_resolution_checkbox"),
            variable=self.use_source,
            command=self.follow_use_source,
        ).pack(anchor="w", pady=px(0, 4))
        self.lock = tk.BooleanVar(value=True)
        self._lock_cb = tk.Checkbutton(
            box, text=t("webm_maker.lock_aspect_ratio"), variable=self.lock
        )
        self._lock_cb.pack(anchor="w")
        self.w = _Side(1920)
        self.h = _Side(1080)
        self._side(box, self.w, "crop.width_label", 7680, (8, 2), self._apply_w)
        self._side(box, self.h, "crop.height_label", 4320, (2, 4), self._apply_h)
        self._build_presets(box)

    def _side(
        self,
        box: tk.LabelFrame,
        side: _Side,
        key: str,
        top: int,
        pady: tuple[int, int],
        apply: Callable[[int], object],
    ) -> None:
        row = tk.Frame(box)
        row.pack(fill="x", pady=px(*pady))
        tk.Label(row, text=t(key), width=7, anchor="e").pack(side="left")
        side.slider = tk.Scale(
            row,
            variable=side.var,
            from_=128,
            to=top,
            resolution=2,
            orient="horizontal",
            length=px(200),
            command=lambda val: self._slid(val, apply),
        )
        side.slider.pack(side="left", padx=px(6))
        side.entry = tk.Entry(
            row,
            textvariable=side.typed,
            width=6,
            justify="center",
            validate="key",
            validatecommand=(row.register(_digits_or_empty), "%P"),
        )
        side.entry.pack(side="left")
        side.entry.bind("<Return>", lambda _e: self._typed(side, apply))
        side.entry.bind("<FocusOut>", lambda _e: self._typed(side, apply))
        # slider moves show in the box, unless it's being typed in
        on_write(side.var, lambda: self._mirror(side))

    def _build_presets(self, box: tk.LabelFrame) -> None:
        row = tk.Frame(box)
        row.pack(anchor="w", pady=px(4, 0))
        self._presets_label = tk.Label(
            row, text=t("scene_detect.presets_label"), fg=CLR["fgdim"], font=(UI_FONT, 8)
        )
        self._presets_label.pack(side="left", padx=px(0, 4))
        self._preset_btns: list[tk.Button] = []
        for label, w, h in _PRESETS:
            btn = tk.Button(
                row,
                text=label,
                width=5,
                bg="#333",
                fg=CLR["fg"],
                font=(UI_FONT, 7),
                command=lambda ww=w, hh=h: self.set_size(ww, hh),
            )
            btn.pack(side="left", padx=px(1))
            self._preset_btns.append(btn)

    def follow_use_source(self) -> None:
        """The source's resolution greys out the rest (unlocking turns the aspect lock on)."""
        locked = self.use_source.get()
        state = "disabled" if locked else "normal"
        for w in (
            self._lock_cb,
            self.w.slider,
            self.w.entry,
            self.h.slider,
            self.h.entry,
            self._presets_label,
            *self._preset_btns,
        ):
            w.config(state=state)
        if not locked:
            self.lock.set(True)

    def set_size(self, w: int, h: int, *, sliders_to: bool = False) -> None:
        """Both sides at once (*sliders_to*: and the sliders reach at least that far)."""
        self._updating = True
        try:
            for side, value in ((self.w, w), (self.h, h)):
                side.var.set(value)
                side.typed.set(str(value))
            if sliders_to:
                self.w.slider.config(to=max(7680, w))
                self.h.slider.config(to=max(4320, h))
        finally:
            self._updating = False

    def _slid(self, val: str, apply: Callable[[int], object]) -> None:
        """A slider dragged: committed like a typed value."""
        if self._updating:
            return
        with contextlib.suppress(ValueError, TypeError):
            apply(int(float(val)))

    def _typed(self, side: _Side, apply: Callable[[int], object]) -> None:
        """Return or leaving the box: apply what's typed, or show the value again."""
        raw = side.typed.get().strip()
        try:
            value = int(raw) if raw else 0
        except ValueError:
            value = 0
        if value < 2:
            side.typed.set(str(side.var.get()))
            return
        apply(value)

    def _apply_w(self, w: int) -> None:
        """Snap even, set it, and (locked) the height to the source's shape."""
        if w < 2:
            return
        w = snap_even(w)
        aspect = self._loaded.aspect
        h = snap_even(round(w / aspect)) if self.lock.get() and aspect else None
        self._set_sides(w, h)

    def _apply_h(self, h: int) -> None:
        if h < 2:
            return
        h = snap_even(h)
        aspect = self._loaded.aspect
        w = snap_even(round(h * aspect)) if self.lock.get() and aspect else None
        self._set_sides(w, h)

    def _set_sides(self, w: int | None, h: int | None) -> None:
        self._updating = True
        try:
            for side, value in ((self.w, w), (self.h, h)):
                if value is not None:
                    side.var.set(value)
                    side.typed.set(str(value))
        finally:
            self._updating = False

    def _mirror(self, side: _Side) -> None:
        """A side's value changed (a slider, a preset): its box follows, unless this
        box did it or is being typed in."""
        if self._updating:
            return
        try:
            if side.entry.focus_get() is side.entry:
                return
        except (KeyError, tk.TclError):  # focus_get() can raise while closing
            return
        side.typed.set(str(side.var.get()))

    def size(self) -> tuple[int, int] | None:
        """The size to scale to (None: the source's)."""
        if self.use_source.get():
            return None
        size = (self.w.var.get(), self.h.var.get())
        return None if size == (self._loaded.width, self._loaded.height) else size
