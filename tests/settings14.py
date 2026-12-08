"""tests/settings14.py - what 1.4 (the Tk window) recorded about each page: the
settings a Builder recipe, preset or job file saves (names and starting values),
and for the Builder's Quick adjustments the commands they made
(tests/settings_14/<page>.json).  The Qt pages must keep them, so everything a
person saved with 1.4 opens in 1.5."""

from __future__ import annotations

import json
import os
import re
from typing import Any

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings_14")

_TMP = re.compile(r"(/tmp|/var/folders)/[^\s'\"]*?/")
_RANDOM = re.compile(r"\b([A-Za-z]+_)[a-z0-9_]{8}(?=/)")  # tempfile.mkdtemp's names
_APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_HOME = os.path.expanduser("~")


def _escaped_app() -> dict[str, str]:
    """The app's folder as it appears inside a filter (Windows: D\\\\:/a/... - the
    drive's colon escaped, forward slashes)."""
    from core.filters import filter_path

    return {filter_path(_APP): "<app>"}


def normalise_command(cmd: list[str], replacements: dict[str, str]) -> list[str]:
    """*cmd* with machine-specific paths swapped for names, so it compares anywhere."""
    out = []
    for arg in cmd:
        s = str(arg)
        for real, name in {
            **replacements,
            **_escaped_app(),
            _APP: "<app>",
            _HOME: "<home>",
        }.items():
            if real:
                s = s.replace(real, name)
        if os.sep == "\\" and "<" in s:  # 1.4 was recorded on Linux: one separator for paths
            s = s.replace("\\", "/")
        out.append(_RANDOM.sub(r"\1XXXXXXXX", _TMP.sub("<tmp>/", s)))
    return out


def load(name: str) -> dict[str, Any] | None:
    """What 1.4 recorded for *name* ("page-sharpen", "quick-fade"), or None."""
    path = os.path.join(HERE, f"{name}.json")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)
