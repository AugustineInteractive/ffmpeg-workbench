"""
tabs/builder/catalog.py - which tools can be a step in the All-in-One Builder.

The catalog itself is core/step_catalog.py (the Qt window uses it too); this
adds the menu's section headings as the Tk window writes them.
"""

from __future__ import annotations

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
    groups,
    icon,
    kind_of,
    known,
    name,
    one_video,
    own_format,
    placed,
)
from tabs.kit import labels


def menu() -> list[tuple[str, list[str]]]:
    """The "Add a step" menu: (section heading, step kinds), sidebar order."""
    return [(labels.menu_section(c), kinds) for c, kinds in groups()]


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
    "groups",
    "icon",
    "kind_of",
    "known",
    "menu",
    "name",
    "one_video",
    "own_format",
    "placed",
]
