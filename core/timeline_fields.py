"""core/timeline_fields.py - which settings the Timeline Editor shows for a clip
(both windows): the number boxes, their names and limits, and which of them fit
the chosen clip.

Only what fits the clip shows: timing and fades for all; trimming, speed and
volume for video and sound; the crossfade for main-track clips; an effect for
pictures; size, place and opacity for overlays and text (with keyframes); the
words and their look for text."""

from __future__ import annotations

from typing import NamedTuple

from core.i18n import Labels


class NumberField(NamedTuple):
    attr: str
    label: str
    lo: float
    hi: float


TIMING = (NumberField("start", "Starts at (s):", 0.0, 36000.0),)
SOURCE = (
    NumberField("src_in", "From (s, in the source):", 0.0, 36000.0),
    NumberField("src_out", "To (s, 0 = the end):", 0.0, 36000.0),
    NumberField("speed", "Speed (×):", 0.1, 16.0),
    NumberField("volume", "Volume (1 = as it is):", 0.0, 4.0),
)
LENGTH = (NumberField("length", "Length (s):", 0.1, 36000.0),)
FADES = (
    NumberField("fade_in", "Fade in (s):", 0.0, 60.0),
    NumberField("fade_out", "Fade out (s):", 0.0, 60.0),
)
CROSSFADE = (NumberField("crossfade", "Crossfade in (s):", 0.0, 30.0),)
PLACE = (
    NumberField("size", "Size (% of the width):", 1.0, 200.0),
    NumberField("x", "Centre - across (%):", -50.0, 150.0),
    NumberField("y", "Centre - down (%):", -50.0, 150.0),
    NumberField("opacity", "Opacity (0-1):", 0.0, 1.0),
)
TEXT_PLACE = tuple(f for f in PLACE if f.attr != "size")
FONT_SIZE = (NumberField("font_size", "Text size:", 8.0, 400.0),)
#: the boxes' names, translated (the tables above keep the English)
FIELD_NAMES = Labels(
    "timeline.field",
    {
        "start": "Starts at (s):",
        "src_in": "From (s, in the source):",
        "src_out": "To (s, 0 = the end):",
        "speed": "Speed (×):",
        "volume": "Volume (1 = as it is):",
        "length": "Length (s):",
        "fade_in": "Fade in (s):",
        "fade_out": "Fade out (s):",
        "size": "Size (% of the width):",
        "x": "Centre - across (%):",
        "y": "Centre - down (%):",
        "opacity": "Opacity (0-1):",
        "crossfade": "Crossfade in (s):",
        "font_size": "Text size:",
    },
)


def timing(track_kind: str, clip_kind: str) -> tuple[NumberField, ...]:
    """When the clip plays and how it fades (every clip)."""
    middle = SOURCE if clip_kind in ("video", "audio") else LENGTH
    return TIMING + middle + FADES + (CROSSFADE if track_kind == "main" else ())


def placing(track_kind: str, clip_kind: str) -> tuple[NumberField, ...]:
    """Where it sits over the picture (overlays and text; nothing for others)."""
    if clip_kind == "text":
        return TEXT_PLACE
    return PLACE if track_kind == "overlay" else ()


def has_effect(clip_kind: str) -> bool:
    return clip_kind in ("video", "image")


def has_keyframes(track_kind: str, clip_kind: str) -> bool:
    return clip_kind == "text" or track_kind == "overlay"


def clamp(field: NumberField, text: str) -> float | None:
    """What was typed in *field*, kept within its limits (None: not a number)."""
    try:
        value = float(text.strip().replace(",", "."))
    except ValueError:
        return None
    return min(max(value, field.lo), field.hi)
