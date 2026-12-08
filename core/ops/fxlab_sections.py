"""
core/ops/fxlab_sections.py - how the Special Effects labs list their effects: the
sections (core/ops/fxlab_labels.py names them) and the effects in each, in order.
"""

from __future__ import annotations

from typing import NamedTuple


class Section(NamedTuple):
    """One row of SECTIONS: the page (fxlab group), the heading, its effects."""

    group: str
    name: str
    effects: tuple[str, ...]


#: the lists' sections, in order: (group, section, effects)
SECTIONS: tuple[Section, ...] = (
    Section(
        "stylize",
        "colour",
        (
            "noir",
            "sepia",
            "duotone",
            "film",
            "teal_orange",
            "cinema",
            "colour_splash",
            "infrared",
            "solarize",
            "negative",
            "thermal",
            "rainbow",
        ),
    ),
    Section(
        "stylize",
        "camera",
        ("old_film", "vhs", "crt", "night_vision", "security_cam", "hologram", "underwater"),
    ),
    Section(
        "stylize",
        "art",
        (
            "posterize",
            "cartoon",
            "sketch",
            "watercolour",
            "halftone",
            "pop_art",
            "neon",
            "emboss",
            "led",
            "pixelate",
            "retro",
        ),
    ),
    Section("stylize", "light", ("glow", "dreamy", "light_leak", "spotlight", "miniature")),
    Section(
        "distort",
        "pattern",
        (
            "kaleidoscope",
            "kaleido_tiles",
            "mirror",
            "tiles",
            "shuffle_tiles",
            "droste",
            "tiny_planet",
        ),
    ),
    Section(
        "distort",
        "warp",
        (
            "swirl",
            "ripple",
            "fisheye",
            "frosted",
            "heat_haze",
            "pixel_smear",
            "chromatic",
            "spin",
            "shake",
            "zoom_pulse",
            "zoom_blur",
            "speed_lines",
        ),
    ),
    Section(
        "distort",
        "time",
        ("trails", "ghost", "time_echo", "delay_grid", "motion_xray", "strobe", "step_print"),
    ),
    Section("distort", "glitch", ("glitch", "static", "rain", "snow")),
)
