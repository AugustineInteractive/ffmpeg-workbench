"""WebM Maker: the output resolution - the source's, or a width and height (each a
slider and a box, kept to the source's shape when locked) with quick presets."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from gui.kit.var import BooleanVar, IntVar, StringVar
from gui.pages.social.webm_maker.shared import Loaded, snap_even

PRESETS = [
    ("8K", 7680, 4320),
    ("4K", 3840, 2160),
    ("1440p", 2560, 1440),
    ("1080p", 1920, 1080),
    ("720p", 1280, 720),
    ("480p", 854, 480),
    ("360p", 640, 360),
]


class Side:
    """One side (width or height): its value (what the encoder gets) and the box's
    text (applied when the typing is done, so typing doesn't fight the slider)."""

    def __init__(self, value: int) -> None:
        self.var = IntVar(value)
        self.typed = StringVar(str(value))
        self.top = 7680


class ResolutionBox(QObject):
    """Starts on the source's resolution (everything else greyed)."""

    page_part = True
    changed = Signal()

    def __init__(self, loaded: Loaded) -> None:
        super().__init__()
        self._loaded = loaded
        self.use_source = BooleanVar(True)
        self.lock = BooleanVar(True)
        self.w = Side(1920)
        self.h = Side(1080)
        self.h.top = 4320
        self.use_source.trace_add("write", lambda *_: self.follow_use_source())

    def follow_use_source(self) -> None:
        """Unlocking from the source's size turns the aspect lock on."""
        if not self.use_source.get():
            self.lock.set(True)

    def set_size(self, w: int, h: int, *, sliders_to: bool = False) -> None:
        """Both sides at once (*sliders_to*: and the sliders reach at least that far)."""
        self._set_sides(w, h)
        if sliders_to:
            self.w.top, self.h.top = max(7680, w), max(4320, h)
            self.changed.emit()

    @Slot(int, int)
    def preset(self, w: int, h: int) -> None:
        self.set_size(w, h)

    @Slot(int)
    def slide_w(self, w: int) -> None:
        self._apply_w(w)

    @Slot(int)
    def slide_h(self, h: int) -> None:
        self._apply_h(h)

    @Slot()
    def typed_w(self) -> None:
        self._typed(self.w, self._apply_w)

    @Slot()
    def typed_h(self) -> None:
        self._typed(self.h, self._apply_h)

    def _typed(self, side: Side, apply: Any) -> None:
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
        for side, value in ((self.w, w), (self.h, h)):
            if value is not None:
                side.var.set(value)
                side.typed.set(str(value))

    def size(self) -> tuple[int, int] | None:
        """The size to scale to (None: the source's)."""
        if self.use_source.get():
            return None
        size = (int(self.w.var.get()), int(self.h.var.get()))
        return None if size == (self._loaded.width, self._loaded.height) else size

    # QML ─────────────────────────────────────────────────────────────────────
    def _g_vars(self) -> dict[str, QObject]:
        return {
            "useSource": self.use_source,
            "lock": self.lock,
            "w": self.w.var,
            "wTyped": self.w.typed,
            "h": self.h.var,
            "hTyped": self.h.typed,
        }

    def _g_tops(self) -> dict[str, int]:
        return {"w": self.w.top, "h": self.h.top}

    def _g_presets(self) -> list[dict[str, Any]]:
        return [{"text": label, "w": w, "h": h} for label, w, h in PRESETS]

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    tops = Property("QVariantMap", _g_tops, notify=changed)  # type: ignore[assignment]
    presets = Property("QVariantList", _g_presets, constant=True)  # type: ignore[assignment]
