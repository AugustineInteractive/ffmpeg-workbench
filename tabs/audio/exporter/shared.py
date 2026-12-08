"""What every part of the Audio Converter uses: helpers and constants."""

from __future__ import annotations

from enum import StrEnum

from core.i18n import Choices

# ── Format definitions ───────────────────────────────────────────────────────
#  key: (extension, codec_args, supports_bitrate, supports_vbr, supports_bit_depth)
CHANNEL_LAYOUTS = Choices(
    "exporter.channels",
    {
        "Auto (keep original)": "",
        "Mono": "1",
        "Stereo": "2",
        "Stereo - Pro Logic II (surround in the stereo)": "dpl2",
        "2.1 (3ch)": "3",
        "4.0 Quad": "4",
        "5.0 Surround": "5",
        "5.1 Surround": "6",
        "7.1 Surround": "8",
    },
)


class SizeUnit(StrEnum):
    KB = "KB"
    MB = "MB"


#: the sample-rate drop-down: what it shows -> the rate ("" = the source's)
SAMPLE_RATES = {"Auto": ""} | {
    f"{r} Hz": str(r)
    for r in (8000, 11025, 16000, 22050, 32000, 44100, 48000, 88200, 96000, 176400, 192000)
}
