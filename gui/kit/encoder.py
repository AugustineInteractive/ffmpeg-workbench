"""gui/kit/encoder.py - choosing how video is encoded (Tk's EncoderPanel): codec,
quality, speed, the graphics card or not, 10-bit.  ``Wb.EncoderBox { encoder:
page.parts.encoder }`` shows it; ``video_encode(container)`` is what a render uses.

Settings keep 1.4's names (``encoder._codec_var`` ...), holding the text shown."""

from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal

from core import encoders, tasks
from core.errors import AppError
from core.i18n import Labels, t_or
from gui.kit.var import BooleanVar, StringVar

logger = logging.getLogger("crossfader.gui")

CODEC_LABELS = Labels(
    "encoder.codec",
    {
        "h264": "H.264 / AVC (most compatible)",
        "hevc": "H.265 / HEVC (smaller files)",
        "av1": "AV1 (smallest, slower)",
        "vp9": "VP9 (WebM)",
        "prores": "ProRes 422 (editing)",
        "dnxhr": "DNxHR (editing)",
        "ffv1": "FFV1 (lossless archive)",
    },
)
QUALITY_LABELS = Labels(
    "encoder.quality_level",
    {"very_high": "Very High", "high": "High", "good": "Good", "low": "Low", "lowest": "Lowest"},
)
SPEED_LABELS = Labels(
    "encoder.speed_level",
    {
        "fastest": "Fastest",
        "fast": "Fast",
        "balanced": "Balanced",
        "slow": "Slow (smaller)",
        "slowest": "Slowest (smallest)",
    },
)


class EncoderBox(QObject):
    """How video is encoded (see the module's docstring)."""

    page_part = True
    changed = Signal()

    def __init__(
        self,
        *,
        codecs: tuple[str, ...] = ("h264", "hevc", "av1", "vp9"),
        default_codec: str = "h264",
        default_quality: str = "high",
        default_speed: str = "balanced",
        show_ten_bit: bool = True,
        on_change: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self._on_change = on_change
        self._show_ten_bit = show_ten_bit
        self._codecs = [(c, label) for c, label in CODEC_LABELS.items() if c in codecs]
        self._codec_var = StringVar(dict(self._codecs).get(default_codec, self._codecs[0][1]))
        self._quality_var = StringVar(QUALITY_LABELS[encoders.quality_key(default_quality)])
        self._speed_var = StringVar(SPEED_LABELS.get(default_speed) or SPEED_LABELS["balanced"])
        self._hw_var = StringVar(t_or("encoder.hw_auto", "Auto (use GPU if available)"))
        self._ten_bit = BooleanVar(False)
        self._hw_choices = [
            ("auto", self._hw_var.get()),
            ("off", t_or("encoder.hw_off", "Software (best quality per MB)")),
        ]
        self._status = ""
        for var in (
            self._codec_var,
            self._quality_var,
            self._speed_var,
            self._hw_var,
            self._ten_bit,
        ):
            var.trace_add("write", lambda *_: self._changed())
        tasks.submit(encoders.warm, on_done=self._hw_detected, name="EncoderProbe")
        self._changed(notify=False)

    # ── QML ──────────────────────────────────────────────────────────────────
    def _g_codecs(self) -> list[str]:
        return [v for _, v in self._codecs]

    def _g_qualities(self) -> list[str]:
        return list(QUALITY_LABELS.values())

    def _g_speeds(self) -> list[str]:
        return list(SPEED_LABELS.values())

    def _g_hws(self) -> list[str]:
        return [v for _, v in self._hw_choices]

    def _g_status(self) -> str:
        return self._status

    def _g_ten(self) -> bool:
        return self._show_ten_bit

    def _g_vars(self) -> dict[str, QObject]:
        return {
            "codec": self._codec_var,
            "quality": self._quality_var,
            "speed": self._speed_var,
            "hw": self._hw_var,
            "tenBit": self._ten_bit,
        }

    codecChoices = Property("QVariantList", _g_codecs, notify=changed)  # type: ignore[assignment]
    qualityChoices = Property("QVariantList", _g_qualities, constant=True)  # type: ignore[assignment]
    speedChoices = Property("QVariantList", _g_speeds, constant=True)  # type: ignore[assignment]
    hwChoices = Property("QVariantList", _g_hws, notify=changed)  # type: ignore[assignment]
    status = Property(str, _g_status, notify=changed)  # type: ignore[assignment]
    showTenBit = Property(bool, _g_ten, constant=True)  # type: ignore[assignment]
    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]

    # ── Python (as EncoderPanel) ─────────────────────────────────────────────
    @staticmethod
    def _key(var: StringVar, pairs: list[tuple[str, str]], default: str) -> str:
        return {v: k for k, v in pairs}.get(var.get(), default)

    @property
    def codec(self) -> str:
        return self._key(self._codec_var, self._codecs, self._codecs[0][0])

    @property
    def quality(self) -> str:
        return self._key(self._quality_var, list(QUALITY_LABELS.items()), "high")

    @property
    def speed(self) -> str:
        return self._key(self._speed_var, list(SPEED_LABELS.items()), "balanced")

    @property
    def hw(self) -> str:
        return self._key(self._hw_var, self._hw_choices, "auto")

    @property
    def ten_bit(self) -> bool:
        return bool(self._ten_bit.get())

    def set_codec(self, codec: str) -> None:
        label = dict(self._codecs).get(codec)
        if label:
            self._codec_var.set(label)

    def video_encode(
        self, container: str = "mp4", rate: encoders.Rate | None = None
    ) -> encoders.VideoEncode:
        hw = "off" if self.codec in ("prores", "dnxhr", "ffv1") else self.hw
        return encoders.video(
            self.codec,
            self.quality,
            speed=self.speed,
            hw=hw,
            ten_bit=self.ten_bit,
            container=container,
            rate=rate,
        )

    def _hw_detected(self, kinds: list[str]) -> None:
        for k in kinds:
            self._hw_choices.append((k, encoders.HW_LABELS.get(k) or k))
        self.changed.emit()
        self._changed()

    def _changed(self, notify: bool = True) -> None:
        if encoders.ready():  # (else the probe's answer brings it: no program on this thread)
            try:
                ve = self.video_encode()
                self._status = t_or("encoder.using", "Will encode with") + f": {ve.label}"
                self.changed.emit()
            except (ValueError, KeyError, AppError):
                logger.debug("encoder status: best-effort step failed", exc_info=True)
        if notify and self._on_change is not None:
            self._on_change()
