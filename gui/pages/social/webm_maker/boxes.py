"""WebM Maker: the Advanced tab's boxes - a size limit (with the bitrate it leaves)
or a quality (CRF), the speed preset, the codec, the sound, and the extra
options (frame rate, pixel format, metadata, looping, VP9's tiles and row
threading).  QML reads each as ``page.parts.<box>``, its Vars in ``.vars``."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core.i18n import t, t_or
from core.ops import webm
from gui.kit.var import BooleanVar, IntVar, StringVar
from gui.kit.widgets import ChoiceBox
from gui.pages.social.webm_maker.shared import (
    AUDIO_BITRATES,
    AUDIO_OPTIONS,
    PIX_FORMATS,
    QUALITY_LABELS,
    QUALITY_PRESETS,
    Loaded,
    PixFmt,
    QualityPreset,
)

SIZES_MB = [4, 8, 10, 25, 50, 100, 200]


class TargetBox(QObject):
    """Aim at a file size (the video bitrate it leaves shows), or untick it for a
    quality (CRF) seeded by the speed preset; then the speed preset itself.
    *audio_kbps* is the sound's bitrate (0: none)."""

    page_part = True
    changed = Signal()

    def __init__(self, loaded: Loaded, audio_kbps: Callable[[], int]) -> None:
        super().__init__()
        self._loaded = loaded
        self._audio_kbps = audio_kbps
        self._budget, self._budget_ok = "", True
        # defaults ON - preserves the behaviour from before it could be turned off
        self.limit_on = BooleanVar(True)
        self.size_mb = StringVar("8")
        self.crf = IntVar(31)  # the preset reseeds it
        self.quality = StringVar(QUALITY_LABELS[3])
        self.limit_on.trace_add("write", lambda *_: self._limit_toggled())
        self.quality.trace_add("write", lambda *_: self._preset_picked())
        self.size_mb.trace_add("write", lambda *_: self.update_budget())

    def preset(self) -> QualityPreset:
        return next(
            (p for p in QUALITY_PRESETS if p.label == self.quality.get()), QUALITY_PRESETS[3]
        )

    def _limit_toggled(self) -> None:
        """The size controls or the CRF - never both."""
        if not self.limit_on.get():
            self.crf.set(self.preset().crf)
        self.update_budget()

    def _preset_picked(self) -> None:
        """A new speed preset reseeds the CRF while it shows."""
        if not self.limit_on.get():
            self.crf.set(self.preset().crf)

    def update_budget(self) -> None:
        """The video bitrate the size limit leaves for this source."""
        try:
            size_mb = float(self.size_mb.get())
        except ValueError:
            return
        dur = self._loaded.duration
        if dur > 0:
            kbps = webm.video_budget(size_mb, dur, self._audio_kbps())
            self._budget = t(
                "webm_maker.video_kbps_0f_kbps_video_bitrate_size",
                video_kbps=kbps,
                size_mb=size_mb,
                dur=dur,
            )
            self._budget_ok = kbps > 100
        else:
            self._budget = t("webm_maker.load_a_source_file_to_see_bitrate_estimate")
            self._budget_ok = True
        self.changed.emit()

    def crf_value(self) -> int:
        try:
            return int(self.crf.get())
        except (ValueError, TypeError):
            raise ValueError("CRF must be a whole number between 0 and 63.") from None

    # QML ─────────────────────────────────────────────────────────────────────
    def _g_vars(self) -> dict[str, QObject]:
        return {
            "limit": self.limit_on,
            "size": self.size_mb,
            "crf": self.crf,
            "quality": self.quality,
        }

    def _g_budget(self) -> str:
        return self._budget

    def _g_budget_ok(self) -> bool:
        return self._budget_ok

    def _g_lists(self) -> dict[str, Any]:
        return {"sizes": SIZES_MB, "qualities": QUALITY_LABELS}

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    budget = Property(str, _g_budget, notify=changed)  # type: ignore[assignment]
    budgetOk = Property(bool, _g_budget_ok, notify=changed)  # type: ignore[assignment]
    lists = Property("QVariantMap", _g_lists, constant=True)  # type: ignore[assignment]


class CodecBox(QObject):
    """VP9, VP8 or AV1, and two passes."""

    page_part = True

    def __init__(self) -> None:
        super().__init__()
        self.codec = StringVar("VP9")
        self.two_pass = BooleanVar(True)

    def _g_vars(self) -> dict[str, QObject]:
        return {"codec": self.codec, "twoPass": self.two_pass}

    def _g_codecs(self) -> list[dict[str, str]]:
        return [
            {
                "value": "VP9",
                "text": t_or(
                    "webm_maker.vp9_better_compression_recommended",
                    "VP9  (better compression, recommended)",
                ),
            },
            {
                "value": "VP8",
                "text": t_or(
                    "webm_maker.vp8_wider_legacy_compatibility", "VP8  (wider legacy compatibility)"
                ),
            },
            {"value": "AV1", "text": t("webm_maker.av1_smallest_files")},
        ]

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    codecs = Property("QVariantList", _g_codecs, constant=True)  # type: ignore[assignment]


class SoundBox(QObject):
    """The sound's codec (or none) and bitrate; *on_change* when either changes."""

    page_part = True

    def __init__(self, on_change: Callable[[], object]) -> None:
        super().__init__()
        self.codec = StringVar(t_or("webm_maker.opus_recommended", "Opus  (recommended)"))
        self.bitrate = StringVar("128k")
        for var in (self.codec, self.bitrate):
            var.trace_add("write", lambda *_: on_change())

    def encoder(self) -> str | None:
        """The sound's encoder (None: no sound)."""
        return AUDIO_OPTIONS.get(self.codec.get())

    def kbps(self) -> int:
        """The bitrate the size budget counts (0 without sound)."""
        return webm.audio_kbps(self.bitrate.get()) if self.encoder() else 0

    def _g_vars(self) -> dict[str, QObject]:
        return {"codec": self.codec, "bitrate": self.bitrate}

    def _g_lists(self) -> dict[str, list[str]]:
        return {"codecs": list(AUDIO_OPTIONS), "bitrates": AUDIO_BITRATES}

    @Slot(result=bool)
    def silent(self) -> bool:
        return self.encoder() is None

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    lists = Property("QVariantMap", _g_lists, constant=True)  # type: ignore[assignment]


class ExtrasBox(QObject):
    """The frame rate, pixel format, metadata, looping, and VP9's own options."""

    page_part = True

    def __init__(self) -> None:
        super().__init__()
        self.fps = StringVar("0")
        # "Source" is relabelled with the detected format once a file loads
        self.pixfmt = ChoiceBox(PIX_FORMATS, PixFmt.SOURCE)
        self.strip_meta = BooleanVar(True)
        self.loop = BooleanVar(False)
        self.tile_cols = StringVar("2")
        self.row_mt = BooleanVar(True)

    def show_source_pixfmt(self, pixfmt: str) -> None:
        """The first choice names the source's own pixel format, once known."""
        self.pixfmt.relabel(
            PixFmt.SOURCE, f"Source ({pixfmt})" if pixfmt else PIX_FORMATS[PixFmt.SOURCE]
        )

    def _g_vars(self) -> dict[str, QObject]:
        return {
            "fps": self.fps,
            "stripMeta": self.strip_meta,
            "loop": self.loop,
            "tileCols": self.tile_cols,
            "rowMt": self.row_mt,
        }

    def _g_pix(self) -> QObject:
        return self.pixfmt

    def _g_lists(self) -> dict[str, list[str]]:
        return {"fps": ["0", "24", "25", "30", "50", "60"], "tiles": ["0", "1", "2", "3", "4", "6"]}

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    pix = Property(QObject, _g_pix, constant=True)  # type: ignore[assignment]
    lists = Property("QVariantMap", _g_lists, constant=True)  # type: ignore[assignment]
