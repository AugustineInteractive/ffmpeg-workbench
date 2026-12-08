"""
tabs/builder/catalog.py - which tools can be a step in the All-in-One Builder.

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

from core import custom_tabs
from core.step_catalog import (
    ONE_VIDEO,
    OWN_COMMAND,
    OWN_FORMAT,
    OWN_PYTHON,
    PLACED,
    QUICK,
    STEP_TOOLS,
    alone,
    custom_steps,
    design,
    kind_of,
    known,
    menu_kinds,
    one_video,
    own_format,
    placed,
)
from core.tools import spec
from tabs.kit import labels

__all__ = [
    "ONE_VIDEO",
    "OWN_COMMAND",
    "OWN_FORMAT",
    "OWN_PYTHON",
    "PLACED",
    "QUICK",
    "STEP_TOOLS",
    "alone",
    "custom_steps",
    "design",
    "icon",
    "kind_of",
    "known",
    "menu",
    "name",
    "one_video",
    "own_format",
    "placed",
]


def name(kind: str) -> str:
    """A step kind's name, as the person reads it."""
    from core.i18n import t

    tool = kind_of(kind)
    if tool is not None:
        return labels.tool(tool)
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


def menu() -> list[tuple[str, list[str]]]:
    """The "Add a step" menu: (section heading, step kinds), sidebar order."""
    return [(labels.menu_section(c), kinds) for c, kinds in menu_kinds()]
