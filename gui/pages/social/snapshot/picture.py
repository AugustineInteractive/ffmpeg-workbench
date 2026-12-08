"""Snapshot: the "Picture" box - what's done to the frame (accurate colours,
pixel shape, HDR, interlacing, black bars, 16-bit), its size, sharpening and
noise reduction, and brightness, contrast and saturation."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, TypeVar

from PySide6.QtCore import Property, QObject, Signal

from core.i18n import Labels, t_or
from core.ops.snapshot import Box, Picture
from gui.kit.var import BooleanVar, DoubleVar, StringVar, Var

K = TypeVar("K")

SIZES = Labels(
    "snapshot.sizes",
    {"own": "The video's own size", "half": "Half size", "double": "Double size (upscaled)"},
)
LEVELS = Labels(
    "snapshot.level",
    {"off": "Off", "subtle": "Subtle", "light": "Light", "medium": "Medium", "strong": "Strong"},
)
SHARPEN = {0.0: LEVELS["off"], 0.3: LEVELS["subtle"], 0.6: LEVELS["medium"], 0.9: LEVELS["strong"]}
DENOISE = {0: LEVELS["off"], 2: LEVELS["light"], 4: LEVELS["medium"], 7: LEVELS["strong"]}

#: the six ticks: (setting, its text, what it does)
CHECKS = (
    ("accurate", ("snapshot.accurate_colours", "Accurate colours"), "snapshot.tip.accurate"),
    ("square", ("snapshot.correct_the_pixel_shape", "Correct the pixel shape"), "snapshot.tip.square"),
    ("tonemap", ("snapshot.hdr_to_normal_colours", "HDR to normal colours"), "snapshot.tip.tonemap"),
    ("deint", ("snapshot.remove_interlacing_combs", "Remove interlacing combs"), "snapshot.tip.deint"),
    ("crop", ("snapshot.crop_black_bars", "Crop black bars"), "snapshot.tip.crop"),
    ("deep", ("snapshot.16_bit_png", "16-bit PNG"), "snapshot.tip.deep"),
)  # fmt: skip


class PictureBox(QObject):
    """The picture's settings (*changed* after any); QML: ``page.parts.picture``."""

    page_part = True
    usableChanged = Signal()

    def __init__(self, changed: Callable[[], object]) -> None:
        super().__init__()
        self._changed = changed
        self.accurate_var = BooleanVar(True)
        self.square_var = BooleanVar(True)
        self.tonemap_var = BooleanVar(True)
        self.deint_var = BooleanVar(True)
        self.crop_var = BooleanVar(False)
        self.deep_var = BooleanVar(False)
        self.size_var = StringVar(SIZES["own"])
        self.sharpen_var = StringVar(SHARPEN[0.0])
        self.denoise_var = StringVar(DENOISE[0])
        self.brightness_var = DoubleVar(0.0)
        self.contrast_var = DoubleVar(1.0)
        self.saturation_var = DoubleVar(1.0)
        #: the ticks that mean something for this video ("tonemap": HDR only...)
        self.usable: dict[str, bool] = {key: True for key, _text, _tip in CHECKS}
        every: list[Var[Any]] = [
            self.accurate_var, self.square_var, self.tonemap_var, self.deint_var, self.crop_var,
            self.deep_var, self.size_var, self.sharpen_var, self.denoise_var,
            self.brightness_var, self.contrast_var, self.saturation_var,
        ]  # fmt: skip
        for var in every:
            var.trace_add("write", lambda *_: self._changed())

    # what the QML shows ────────────────────────────────────────────────────
    def _g_checks(self) -> list[dict[str, object]]:
        return [
            {
                "key": key,
                "var": getattr(self, f"{key}_var"),
                "text": t_or(*text),
                "tip": t_or(tip, ""),
            }
            for key, text, tip in CHECKS
        ]

    def _g_vars(self) -> dict[str, QObject]:
        return {k: v for k, v in vars(self).items() if isinstance(v, Var)}

    def _g_usable(self) -> dict[str, bool]:
        return dict(self.usable)

    def _g_sizes(self) -> list[str]:
        return list(SIZES.values())

    def _g_levels(self) -> list[str]:
        return list(SHARPEN.values())

    def _g_denoise(self) -> list[str]:
        return list(DENOISE.values())

    checks = Property("QVariantList", _g_checks, constant=True)  # type: ignore[assignment]
    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    canUse = Property("QVariantMap", _g_usable, notify=usableChanged)  # type: ignore[assignment]
    sizeChoices = Property("QVariantList", _g_sizes, constant=True)  # type: ignore[assignment]
    sharpenChoices = Property("QVariantList", _g_levels, constant=True)  # type: ignore[assignment]
    denoiseChoices = Property("QVariantList", _g_denoise, constant=True)  # type: ignore[assignment]

    def set_usable(self, **usable: bool) -> None:
        self.usable.update(usable)
        self.usableChanged.emit()

    # ────────────────────────────────────────────────────────────────────────
    def reset(self) -> None:
        self.brightness_var.set(0.0)
        self.contrast_var.set(1.0)
        self.saturation_var.set(1.0)
        self.sharpen_var.set(SHARPEN[0.0])
        self.denoise_var.set(DENOISE[0])
        self._changed()

    @staticmethod
    def _key(table: Mapping[K, str], var: StringVar) -> K:
        return next((k for k, v in table.items() if v == var.get()), next(iter(table)))

    def size(self) -> str:
        return self._key(SIZES, self.size_var)

    def value(self, bars: Box | tuple[()] | None, *, gpu_ok: bool) -> Picture:
        """The picture as set (*bars*: the black bars found, cropped when asked;
        *gpu_ok*: HDR can be tone-mapped on the graphics card)."""
        return Picture(
            accurate=self.accurate_var.get(),
            square_pixels=self.square_var.get(),
            tonemap=self.tonemap_var.get(),
            deinterlace=self.deint_var.get(),
            crop=(bars or None) if self.crop_var.get() else None,
            size=self.size(),
            sharpen=self._key(SHARPEN, self.sharpen_var),
            denoise=self._key(DENOISE, self.denoise_var),
            brightness=round(self.brightness_var.get(), 2),
            contrast=round(self.contrast_var.get(), 2),
            saturation=round(self.saturation_var.get(), 2),
            deep=self.deep_var.get(),
            gpu=self.tonemap_var.get() and gpu_ok,
        )
