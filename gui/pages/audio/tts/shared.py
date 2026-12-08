"""What every part of the TTS Voice-Over uses: the voices, style presets and speech formats."""

from __future__ import annotations

from typing import NamedTuple

from core import tts as tts_core
from core.i18n import Choices, Labels, t, t_or
from core.ops import voiceover as vo


def engine_edge() -> str:
    return t_or("tts.engine_online", "Online neural voices (best quality)")


def engine_system(label: str | None = None) -> str:
    """The offline engine's name (*label*: the system's engine), or "" when there is none."""
    name = tts_core.system_engine_label() if label is None else label
    return t_or("tts.engine_offline", "Offline - {name}").format(name=name) if name else ""


def engines() -> list[str]:
    """The engines this computer has, best first (looks for programs: not on the UI thread)."""
    online = engine_edge() if tts_core.edge_available() else ""
    return [e for e in (online, engine_system()) if e]


class Voice(NamedTuple):
    """One row of VOICES: how it's named, the voice's id, what it sounds like."""

    label: str
    voice_id: str
    description: str


# ── Voice catalogue ───────────────────────────────────────────────────────
VOICES = [
    # (Display name,              edge-tts voice ID,                  description)
    # Brian = en-GB-RyanNeural: the closest Edge TTS match to the famous
    # Amazon Polly "Brian" - warm, natural British male, the voice everyone
    # knows from the internet. (Polly Brian is proprietary; this is the
    # best free equivalent.)
    Voice(
        t("tts.brian_british_male"),
        "en-GB-RyanNeural",
        t("tts.warm_british_male_closest_free_match_to_the_famo"),
    ),
    Voice(
        t("tts.aria_us_female"),
        "en-US-AriaNeural",
        t("tts.warm_expressive_american_female_great_for_ads"),
    ),
    Voice(
        t("tts.jenny_us_female"),
        "en-US-JennyNeural",
        t("tts.friendly_conversational_american_female"),
    ),
    Voice(
        t("tts.guy_us_male"),
        "en-US-GuyNeural",
        t("tts.clear_neutral_american_male_good_for_narration"),
    ),
    Voice(
        t("tts.emma_us_female"),
        "en-US-EmmaMultilingualNeural",
        t("tts.natural_engaging_american_female"),
    ),
    Voice(t("tts.davis_us_male"), "en-US-DavisNeural", t("tts.casual_approachable_american_male")),
    Voice(
        t("tts.sonia_british_female"),
        "en-GB-SoniaNeural",
        t("tts.polished_british_female_professional_tone"),
    ),
    Voice(
        t("tts.thomas_british_male"),
        "en-GB-ThomasNeural",
        t("tts.clear_confident_british_male_great_for_explainer"),
    ),
    Voice(
        t("tts.natasha_au_female"),
        "en-AU-NatashaNeural",
        t("tts.clear_australian_female_friendly_and_bright"),
    ),
    Voice(
        t("tts.clara_ca_female"),
        "en-CA-ClaraNeural",
        t("tts.smooth_canadian_female_neutral_and_trustworthy"),
    ),
]

VOICE_NAMES = [v.label for v in VOICES]
VOICE_IDS = {v.label: v.voice_id for v in VOICES}
VOICE_DESCS = {v.label: v.description for v in VOICES}

# ── Style presets ─────────────────────────────────────────────────────────
STYLE_PRESETS = Choices(
    "tts.style_presets",
    {
        "Normal": {"rate": "+0%", "pitch": "+0Hz", "volume": "+0%"},
        "Podcast  (warm)": {"rate": "-5%", "pitch": "-2Hz", "volume": "+5%"},
        "Narrator (slow)": {"rate": "-15%", "pitch": "-4Hz", "volume": "+0%"},
        "Fast-read": {"rate": "+25%", "pitch": "+0Hz", "volume": "+0%"},
        "Dramatic": {"rate": "-10%", "pitch": "-8Hz", "volume": "+10%"},
        "Energetic  (ads)": {"rate": "+15%", "pitch": "+4Hz", "volume": "+10%"},
        "Whisper": {"rate": "-20%", "pitch": "-10Hz", "volume": "-20%"},
        "Audiobook": {"rate": "-8%", "pitch": "-2Hz", "volume": "+0%"},
    },
)

# Average reading speed for duration estimate
WORDS_PER_MINUTE_BASE = 150


SPEECH_FORMATS = Labels(
    "tts.speech_formats",
    {
        vo.SpeechFormat.MP3_320: "MP3  320k",
        vo.SpeechFormat.MP3_192: "MP3  192k",
        vo.SpeechFormat.WAV: "WAV  (lossless)",
        vo.SpeechFormat.AAC: "AAC  256k",
        vo.SpeechFormat.FLAC: "FLAC  (lossless)",
    },
)
