"""
core/step_catalog.py - which tools can be a step in the All-in-One Builder
(and an action of a custom tab, a job of the Batch Processor).

A step tool takes one video and makes one file from it.  Tools that combine
several clips, make many files, record or download aren't steps.

* ``OWN_FORMAT`` - tools whose encoding is the point (a GIF, a WebM, a target
  size, sound only): they decide the file the builder makes when last, and
  their output settings stay visible in their pop-up.
* ``PLACED`` - tools whose settings are positions or times on the picture:
  when an earlier step changes, they are flagged for a check.
* ``ONE_VIDEO`` - tools whose settings only make sense for the video they
  were set up on (the Text Blurrer's picks): a recipe used on another video
  asks for them to be set up again.

Besides the tools: the builder's own Quick adjustments (``QUICK``), a custom
tab with one file in and one out (its id, ``custom:...``), and - inside a
custom tab only - the person's own FFmpeg command (``OWN_COMMAND``) and
Python code (``OWN_PYTHON``), which always run on their own, as written.
"""

from __future__ import annotations

import re
from typing import Final

from core import custom_tabs
from core.i18n import t
from core.tools import Category, ToolId, spec

QUICK: Final = "quick"  # the builder's own "Quick adjustments" step
OWN_COMMAND: Final = "own_command"  # a custom tab's own FFmpeg command
OWN_PYTHON: Final = "own_python"  # a custom tab's own Python code

STEP_TOOLS: Final[tuple[ToolId, ...]] = (
    # Cutting room
    ToolId.QUICK_TRIMMER,
    ToolId.MANUAL_CROP,
    ToolId.ROTATE_AND_FLIP,
    ToolId.FREEZE_FRAME,
    ToolId.VIDEO_REVERSER,
    ToolId.CLIP_LOOPER,
    ToolId.SMART_REFRAME,
    # Social & format
    ToolId.SHORTIFIER,
    ToolId.AUTO_CROPPER,
    ToolId.WATERMARKER,
    ToolId.IMAGE_WATERMARK,
    ToolId.HARD_SUBBER,
    ToolId.ANIMATED_TITLES,
    ToolId.INTRO_OUTRO_MAKER,
    ToolId.PRO_GIF_MAKER,
    ToolId.WEBM_MAKER,
    ToolId.THUMBNAIL_MAKER,
    # Audio
    ToolId.SILENCE_REMOVER,
    ToolId.LOUDNESS_NORMALIZER,
    ToolId.AUDIO_DYNAMICS,
    ToolId.AUDIO_SYNC_SHIFTER,
    ToolId.MUTER,
    ToolId.AUDIO_REPLACER,
    ToolId.AUDIO_MIXER,
    ToolId.MUSIC_DUCKER,
    ToolId.VOICE_ISOLATION,
    ToolId.VOICE_CHANGER,
    ToolId.LAUGH_TRACK_REMOVER,
    ToolId.TTS_VOICE_OVER,
    ToolId.AUDIO_EXTRACTOR,
    ToolId.AUDIO_CONVERTER,
    # Transcoder
    ToolId.RESOLUTION_SCALER,
    ToolId.FRAMERATE_INTERPOLATOR,
    ToolId.HDR_TO_SDR,
    ToolId.UNIVERSAL_DOWNSIZER,
    ToolId.FORMAT_CONVERTER,
    # Colour & visuals
    ToolId.BASIC_COLOUR_CORRECTOR,
    ToolId.LUT_APPLICATOR,
    ToolId.COLOUR_MATCH,
    ToolId.SPECIAL_EFFECTS,
    ToolId.SPEED_RAMPER,
    ToolId.DESHAKER,
    ToolId.DENOISE,
    ToolId.DEINTERLACE,
    ToolId.SHARPEN,
    ToolId.GREEN_SCREEN_KEYER,
    ToolId.PICTURE_IN_PICTURE,
    ToolId.PRIVACY_BLUR,
    ToolId.TEXT_BLURRER,
    ToolId.ANIMATED_ZOOM,
)

OWN_FORMAT: Final = frozenset(
    {
        ToolId.PRO_GIF_MAKER,
        ToolId.WEBM_MAKER,
        ToolId.THUMBNAIL_MAKER,
        ToolId.AUDIO_EXTRACTOR,
        ToolId.AUDIO_CONVERTER,
        ToolId.UNIVERSAL_DOWNSIZER,
        ToolId.FORMAT_CONVERTER,
    }
)

PLACED: Final = frozenset(
    {
        ToolId.QUICK_TRIMMER,
        ToolId.MANUAL_CROP,
        ToolId.FREEZE_FRAME,
        ToolId.CLIP_LOOPER,
        ToolId.WATERMARKER,
        ToolId.IMAGE_WATERMARK,
        ToolId.HARD_SUBBER,
        ToolId.ANIMATED_TITLES,
        ToolId.THUMBNAIL_MAKER,
        ToolId.MUTER,
        ToolId.PICTURE_IN_PICTURE,
        ToolId.PRIVACY_BLUR,
        ToolId.TEXT_BLURRER,
        ToolId.ANIMATED_ZOOM,
        ToolId.SPEED_RAMPER,
        ToolId.TTS_VOICE_OVER,
    }
)

ONE_VIDEO: Final = frozenset({ToolId.TEXT_BLURRER})


def tool_label(tool: ToolId) -> str:
    """A tool's name as shown, translated when a translation exists."""
    name = spec(tool).name
    slug = re.sub(
        r"_+",
        "_",
        name.lower()
        .replace(" ", "_")
        .replace("-", "_")
        .replace("/", "_")
        .replace("&", "")
        .strip("_"),
    )
    translated = t("tab." + slug)
    return name if translated.startswith("tab.") else translated


def kind_of(kind: str) -> ToolId | None:
    """The tool a step kind names (None for the builder's quick step, a custom
    tab, or a custom tab's own command or code)."""
    if kind in (QUICK, OWN_COMMAND, OWN_PYTHON) or custom_tabs.is_custom(kind):
        return None
    return ToolId(kind)


def design(kind: str) -> custom_tabs.TabDesign | None:
    """The custom tab a step kind names (None when it's not one, or was deleted)."""
    if not custom_tabs.is_custom(kind):
        return None
    return next((d for d in custom_tabs.load() if d.id == kind), None)


def name(kind: str) -> str:
    """A step kind's name, as the person reads it."""
    tool = kind_of(kind)
    if tool is not None:
        return tool_label(tool)
    if custom_tabs.is_custom(kind):
        found = design(kind)
        return found.name if found else t("custom.deleted_tab")
    return {
        OWN_COMMAND: t("custom.block.command"),
        OWN_PYTHON: t("custom.block.python"),
    }.get(kind, t("builder.quick"))


def icon(kind: str) -> str:
    tool = kind_of(kind)
    if tool is not None:
        return spec(tool).icon
    if custom_tabs.is_custom(kind):
        found = design(kind)
        return found.icon if found else custom_tabs.DEFAULT_ICON
    return {OWN_COMMAND: "⌨", OWN_PYTHON: "🐍"}.get(kind, "🎛")


def custom_steps() -> list[tuple[str, list[str]]]:
    """The custom tabs that can be a step (one file in, actions, one out), by
    sidebar section: (section's name, their ids)."""
    found: dict[str, list[str]] = {}
    for d in custom_tabs.load():
        if d.is_step:
            found.setdefault(d.category, []).append(d.id)
    return list(found.items())


def groups() -> list[tuple[Category, list[str]]]:
    """The "Add a step" menu: (sidebar section, step kinds), sidebar order."""
    by_section: dict[Category, list[str]] = {}
    for tool in STEP_TOOLS:
        by_section.setdefault(spec(tool).category, []).append(tool.value)
    order = [
        Category.CUTTING,
        Category.SOCIAL,
        Category.AUDIO,
        Category.TRANSCODER,
        Category.VISUALS,
        Category.SETTINGS,
        Category.CUSTOM,
    ]
    for section, ids in custom_steps():
        by_section.setdefault(Category[section], []).extend(ids)
    return [(c, by_section[c]) for c in order if c in by_section]


def known(kind: str) -> bool:
    """True for the kinds a step can be (a recipe may name others)."""
    if custom_tabs.is_custom(kind):
        return design(kind) is not None
    return kind in (QUICK, OWN_COMMAND, OWN_PYTHON) or kind in {tool.value for tool in STEP_TOOLS}


def own_format(kind: str) -> bool:
    return kind in (OWN_COMMAND, OWN_PYTHON) or kind_of(kind) in OWN_FORMAT


def alone(kind: str) -> bool:
    """Never joined with the steps beside it: the person's own command or code runs as written."""
    return kind in (OWN_COMMAND, OWN_PYTHON)


def placed(kind: str) -> bool:
    # a custom tab may hold tools that place things: a check after an earlier step changes
    return kind == QUICK or custom_tabs.is_custom(kind) or kind_of(kind) in PLACED


def one_video(kind: str) -> bool:
    return kind_of(kind) in ONE_VIDEO


MENU_ORDER: Final = (
    Category.CUTTING,
    Category.SOCIAL,
    Category.AUDIO,
    Category.TRANSCODER,
    Category.VISUALS,
    Category.SETTINGS,
    Category.CUSTOM,
)


def menu_kinds() -> list[tuple[Category, list[str]]]:
    """Every step kind by sidebar section, in menu order (custom tabs too)."""
    groups: dict[Category, list[str]] = {}
    for tool in STEP_TOOLS:
        groups.setdefault(spec(tool).category, []).append(tool.value)
    for section, ids in custom_steps():
        groups.setdefault(Category[section], []).extend(ids)
    return [(c, groups[c]) for c in MENU_ORDER if c in groups]
