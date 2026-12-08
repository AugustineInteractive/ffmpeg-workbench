"""Quick adjustments (gui/pages/builder/quick.py): its sections.  Each is switched on
by its heading's tick, holds its own settings and hands the page its part of the
recipe (core/ops/all_in_one.py) - or nothing while it is off.  The settings keep
1.4's names (QuickAdjustPage.RECIPE_KEYS maps them to what recipes saved)."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any, ClassVar

from PySide6.QtCore import Property, QObject

from core.i18n import t_or
from core.ops import all_in_one as aio
from core.ops.quick_choices import RES_PRESETS, SCALE_ALGO, TEXT_POSITIONS
from gui.kit.time_fields import Span
from gui.kit.var import BooleanVar, DoubleVar, StringVar, Var

Source = Callable[[], str]


def num(var: Var[Any], default: float) -> float:
    try:
        return float(var.get())
    except (TypeError, ValueError):
        return default


class Section(QObject):
    """One section: ``enabled`` is its tick; every Var on it is in ``vars`` for QML."""

    page_part = True

    def __init__(self, changed: Callable[[], object]) -> None:
        super().__init__()
        self._cb = changed
        self.enabled = BooleanVar(False)
        self._watch(self.enabled)

    def get(self) -> bool:
        return bool(self.enabled.get())

    def _watch(self, *variables: Var[Any]) -> None:
        for var in variables:
            var.trace_add("write", lambda *_: self._cb())

    def _g_vars(self) -> dict[str, QObject]:
        return {k: v for k, v in self.__dict__.items() if isinstance(v, Var)}

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]


class TrimSection(Section):
    """From and to."""

    def __init__(self, changed: Callable[[], object], source: Source) -> None:
        super().__init__(changed)
        self.range = Span(
            start="0.0",
            end_hint=t_or(
                "hint.blank_to_the_end_of_the_video", "(blank = to the end of the video)"
            ),
            source=source,
            on_change=changed,
        )

    def _g_span(self) -> QObject:
        return self.range

    span_part = Property(QObject, _g_span, constant=True)  # type: ignore[assignment]

    def span(self, notes: list[str]) -> tuple[float, float | None]:
        """(start, end) in seconds; the whole video while off."""
        if not self.get():
            return 0.0, None
        start, end = 0.0, None
        try:
            start = max(0.0, self.range.start.seconds(0.0) or 0.0)
        except ValueError:
            notes.append("trim start is not a time")
        try:
            end = self.range.end.seconds()
        except ValueError:
            notes.append("trim end is not a time")
        if end is not None and end <= start:
            notes.append("trim end must be after the start")
            end = None
        return start, end


class ScaleSection(Section):
    """A new size: a preset or typed, how it's scaled, and black bars or not."""

    def __init__(self, changed: Callable[[], object]) -> None:
        super().__init__(changed)
        self.preset = StringVar(RES_PRESETS.label("1920x1080 (Full HD)"))
        self.width = StringVar("1920")
        self.height = StringVar("1080")
        self.algo = StringVar(next(iter(SCALE_ALGO.keys())))
        self.pad = BooleanVar(False)
        self._watch(self.width, self.height, self.algo, self.pad)
        self.preset.trace_add("write", lambda *_: self._preset_chosen())

    def _g_presets(self) -> list[str]:
        return list(RES_PRESETS)

    def _g_algos(self) -> list[str]:
        return list(SCALE_ALGO.keys())

    presets = Property("QVariantList", _g_presets, constant=True)  # type: ignore[assignment]
    algos = Property("QVariantList", _g_algos, constant=True)  # type: ignore[assignment]

    def _preset_chosen(self) -> None:
        size = RES_PRESETS.get(self.preset.get())
        if size is not None:
            self.width.set(str(size[0]))
            self.height.set(str(size[1]))
        self._cb()

    def value(self) -> aio.Scale | None:
        if not self.get():
            return None
        return aio.Scale(
            self.width.get() or "1920",
            self.height.get() or "1080",
            SCALE_ALGO.get(self.algo.get(), "lanczos"),
            bool(self.pad.get()),
        )


class FpsSection(Section):
    """A new frame rate."""

    def __init__(self, changed: Callable[[], object]) -> None:
        super().__init__(changed)
        self.fps = StringVar("30")
        self._watch(self.fps)

    def value(self) -> str | None:
        return self.fps.get() if self.get() else None


class RotateSection(Section):
    """Turn and mirror."""

    def __init__(self, changed: Callable[[], object]) -> None:
        super().__init__(changed)
        self.rotate = StringVar("0")
        self.flip_h = BooleanVar(False)
        self.flip_v = BooleanVar(False)
        self._watch(self.rotate, self.flip_h, self.flip_v)

    def value(self) -> tuple[str, bool, bool]:
        """(rotation, flip horizontally, flip vertically)."""
        on = self.get()
        return (
            self.rotate.get() if on else "0",
            on and bool(self.flip_h.get()),
            on and bool(self.flip_v.get()),
        )


class SpeedSection(Section):
    """Faster or slower, keeping the voice's pitch or not."""

    def __init__(self, changed: Callable[[], object]) -> None:
        super().__init__(changed)
        self.speed = StringVar("2.0")
        self.keep_pitch = BooleanVar(True)
        self._watch(self.speed, self.keep_pitch)

    def factor(self, notes: list[str]) -> float:
        if not self.get():
            return 1.0
        try:
            return max(0.05, min(float(self.speed.get()), 64.0))
        except ValueError:
            notes.append("speed is not a number")
            return 1.0


class ColourSection(Section):
    """Brightness, contrast, saturation, gamma and hue."""

    DEFAULTS: ClassVar[dict[str, float]] = {
        "brightness": 0.0,
        "contrast": 1.0,
        "saturation": 1.0,
        "gamma": 1.0,
        "hue": 0.0,
    }

    def __init__(self, changed: Callable[[], object]) -> None:
        super().__init__(changed)
        self.brightness = DoubleVar(0.0)
        self.contrast = DoubleVar(1.0)
        self.saturation = DoubleVar(1.0)
        self.gamma = DoubleVar(1.0)
        self.hue = DoubleVar(0.0)
        self._watch(self.brightness, self.contrast, self.saturation, self.gamma, self.hue)

    def reset(self) -> None:
        for name, value in self.DEFAULTS.items():
            var: Var[Any] = getattr(self, name)
            var.set(value)
        self._cb()

    def value(self) -> aio.Colour | None:
        if not self.get():
            return None
        values = (self.brightness, self.contrast, self.saturation, self.gamma, self.hue)
        try:
            return aio.Colour(*(float(v.get()) for v in values))
        except ValueError:
            return aio.Colour()


class DenoiseSection(Section):
    """Less grain: which filter and how hard."""

    def __init__(self, changed: Callable[[], object]) -> None:
        super().__init__(changed)
        self.algo = StringVar("hqdn3d")
        self.strength = StringVar("Medium")
        self._watch(self.algo, self.strength)

    def value(self) -> tuple[str, str] | None:
        return (self.algo.get(), self.strength.get()) if self.get() else None


class SharpenSection(Section):
    """Sharper detail: the kernel's size and how much."""

    def __init__(self, changed: Callable[[], object]) -> None:
        super().__init__(changed)
        self.size = StringVar("5")
        self.amount = StringVar("1.0")
        self._watch(self.size, self.amount)

    def value(self) -> tuple[int, float] | None:
        if not self.get():
            return None
        try:
            return int(self.size.get()) | 1, float(self.amount.get())
        except ValueError:
            return 5, 1.0


class AudioSection(Section):
    """Volume and loudness."""

    def __init__(self, changed: Callable[[], object]) -> None:
        super().__init__(changed)
        self.volume_on = BooleanVar(False)
        self.volume = StringVar("1.50")
        self.loudness_on = BooleanVar(False)
        self.loudness_target = StringVar("-23")
        self._watch(self.volume_on, self.volume, self.loudness_on, self.loudness_target)

    def gain(self) -> float | None:
        return num(self.volume, 1.0) if self.get() and self.volume_on.get() else None

    def loudness(self) -> str | None:
        return self.loudness_target.get() if self.get() and self.loudness_on.get() else None


class TextSection(Section):
    """A caption: what it says, its size, colour and place, and when it shows."""

    def __init__(self, changed: Callable[[], object], source: Source) -> None:
        super().__init__(changed)
        self.text = StringVar("@YourChannel")
        self.size = StringVar("42")
        self.colour = StringVar("white")
        self.place = StringVar(TEXT_POSITIONS.label("Bottom Right"))
        self._watch(self.text, self.size, self.colour, self.place)
        self.shown = Span(
            end_hint=t_or("hint.blank_to_the_end", "(blank = to the end)"),
            source=source,
            on_change=changed,
        )
        self._folder: str | None = None  # where the caption's text file goes

    def _g_places(self) -> list[str]:
        return list(TEXT_POSITIONS.keys())

    def _g_span(self) -> QObject:
        return self.shown

    places = Property("QVariantList", _g_places, constant=True)  # type: ignore[assignment]
    span_part = Property(QObject, _g_span, constant=True)  # type: ignore[assignment]

    def caption(self, notes: list[str]) -> aio.Caption | None:
        if not self.get() or not self.text.get().strip():
            return None
        if self._folder is None:
            from core.paths import temp_dir

            self._folder = temp_dir("allinone_")
        textfile = os.path.join(self._folder, "caption.txt")
        with open(textfile, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(self.text.get())
        enable = None
        try:
            st = self.shown.start.seconds(0.0) or 0.0
            until = self.shown.end.seconds()
            if until is not None:
                enable = f"between(t,{st:.3f},{until:.3f})"
            elif st > 0:
                enable = f"gte(t,{st:.3f})"
        except ValueError:
            notes.append("text times are not valid times")
        return aio.Caption(
            textfile,
            TEXT_POSITIONS.get(self.place.get(), TEXT_POSITIONS["Bottom Right"]),
            (self.size.get() or "42").strip(),
            self.colour.get() or "white",
            enable,
        )


class FadeSection(Section):
    """Fading in and out, with the sound or not."""

    def __init__(self, changed: Callable[[], object]) -> None:
        super().__init__(changed)
        self.fade_in_on = BooleanVar(False)
        self.fade_in = StringVar("1.5")
        self.fade_out_on = BooleanVar(False)
        self.fade_out = StringVar("2.0")
        self.with_sound = BooleanVar(True)
        self._watch(self.fade_in_on, self.fade_in, self.fade_out_on, self.fade_out, self.with_sound)

    def value(self) -> aio.Fades | None:
        if not self.get():
            return None
        return aio.Fades(
            num(self.fade_in, 1.5) if self.fade_in_on.get() else None,
            num(self.fade_out, 2.0) if self.fade_out_on.get() else None,
            bool(self.with_sound.get()),
        )
