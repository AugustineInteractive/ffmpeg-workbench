"""What every part of the WebM Maker uses: helpers and constants."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import NamedTuple

from core.i18n import Labels, t, t_or
from core.ops import webm


class QualityPreset(NamedTuple):
    """One row of QUALITY_PRESETS: how it's named, VP9 cpu-used, VP9 deadline, VP8 cpu-used, quality (CRF)."""

    label: str
    vp9_cpu_used: int
    vp9_deadline: str
    vp8_cpu_used: int
    crf: int


# ─── Quality preset definitions ──────────────────────────────────────────────
# Each entry: (label, vp9_cpu_used, vp9_deadline, vp8_cpu_used, crf_hint)
QUALITY_PRESETS = [
    QualityPreset(t("webm_maker.best_quality_very_very_slow"), 0, "best", 0, 10),
    QualityPreset(t("webm_maker.brilliant_quality_very_slow"), 1, "best", 1, 18),
    QualityPreset(t("webm_maker.great_quality_slow"), 2, "good", 2, 24),
    QualityPreset(t("webm_maker.good_quality_balanced"), 3, "good", 3, 31),
    QualityPreset(t("webm_maker.low_quality_fast"), 4, "good", 4, 40),
    QualityPreset(t("webm_maker.bad_quality_very_fast"), 5, "realtime", 5, 50),
    QualityPreset(t("webm_maker.terrible_quality_very_very_fast"), 8, "realtime", 8, 63),
]
QUALITY_LABELS = [p.label for p in QUALITY_PRESETS]

# Audio codec options
AUDIO_OPTIONS = {
    t("webm_maker.no_audio_option"): None,
    t_or("webm_maker.opus_recommended", "Opus  (recommended)"): "libopus",
    "Vorbis": "libvorbis",
}

AUDIO_BITRATES = ["48k", "64k", "96k", "128k", "160k", "192k", "256k", "320k"]


# ─── Pure helpers (no Tkinter dependency — testable) ────────────────────────
def snap_even(n: int) -> int:
    """Round an integer up to the next even number if it's odd.

    Used for width/height because video codecs reject odd dimensions.
    """
    return n if n % 2 == 0 else n + 1


# Pixel formats supported by libvpx-vp9 / libvpx (VP8). Source pix_fmts
# outside these sets fall back to yuv420p with a console warning.


class PixFmt(StrEnum):
    SOURCE = "source"  # what the file has, when the codec can keep it
    YUV420P = "yuv420p"
    YUVA420P = "yuva420p"
    YUV444P = "yuv444p"
    GBRP = "gbrp"


PIX_FORMATS = Labels(
    "webm_maker.pix_formats",
    {
        PixFmt.SOURCE: "Source (auto-detect)",
        PixFmt.YUV420P: "yuv420p",
        PixFmt.YUVA420P: "yuva420p (transparency)",
        PixFmt.YUV444P: "yuv444p",
        PixFmt.GBRP: "gbrp",
    },
)


@dataclass(slots=True)
class Loaded:
    """What the source turned out to be (set when it's read; the boxes read it)."""

    path: str = ""
    width: int = 0
    height: int = 0
    duration: float = 0.0
    fps: float = 0.0
    pixfmt: str = ""
    has_audio: bool = False
    aspect: float = 1.0

    def source(self) -> webm.Source:
        return webm.Source(
            width=self.width,
            height=self.height,
            fps=self.fps,
            pixfmt=self.pixfmt,
            has_audio=self.has_audio,
        )
