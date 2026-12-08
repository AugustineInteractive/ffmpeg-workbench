"""Every page moved to Qt keeps its 1.4 settings: the same names and the same
starting values as the Tk page had (tests/settings_14/page-<tool>.json), so presets,
job files and Builder recipes saved by 1.4 open in 1.5 unchanged.

A setting a page dropped on purpose is listed in DROPPED with why."""

from __future__ import annotations

import json
import os
from typing import Any

import pytest

pytestmark = [pytest.mark.qt]

GOLDEN = os.path.join(os.path.dirname(os.path.dirname(__file__)), "settings_14")

#: tool -> {setting: why it's gone} (settings the Qt page no longer has, on purpose)
DROPPED: dict[str, dict[str, str]] = {}

#: tool -> {setting: why} (settings whose starting value depends on this computer, as in 1.4)
MACHINE: dict[str, dict[str, str]] = {
    "hdr": {"engine_var": "GPU when a Vulkan driver is found, else CPU"},
}


def _ported() -> list[str]:
    from gui import registry

    return sorted(t.value for t in registry.PAGES)


def _settings(page: Any) -> dict[str, Any]:
    """As tests/golden_pages.recipe_settings records them (one name per setting)."""
    from gui.kit import capture
    from tests.settings14 import normalise_command

    out: dict[str, Any] = {}
    seen: set[int] = set()
    for path, var in sorted(capture.variables(page).items()):
        if id(var) in seen:
            continue
        seen.add(id(var))
        value = var.get()
        if isinstance(value, str):
            value = normalise_command([value], {})[0]
        out[path] = value
    return out


def _same_path(text: str) -> str:
    """1.4 was recorded on Linux: on Windows a path's separators differ, nothing else."""
    return text.replace("\\", "/") if os.sep == "\\" and "<home>" in text else text


@pytest.mark.parametrize("tool", _ported())
def test_the_qt_page_keeps_the_tk_pages_settings(qt, tool):
    path = os.path.join(GOLDEN, f"page-{tool}.json")
    if not os.path.exists(path):
        pytest.skip(f"no 1.4 snapshot for {tool}")
    with open(path, encoding="utf-8") as fh:
        want: dict[str, Any] = json.load(fh).get("settings", {})
    from core.tools import ToolId
    from gui import registry

    spec = registry.spec_of(ToolId(tool))
    assert spec is not None
    got = _settings(spec.load()(qt.shell))  # a new page: as the tool starts
    dropped = DROPPED.get(tool, {})
    missing = sorted(k for k in want if k not in got and k not in dropped)
    assert not missing, f"{tool}: settings the 1.4 page had are gone: {missing}"
    machine = MACHINE.get(tool, {})
    changed = {
        k: (want[k], got[k])
        for k in want
        if k in got and k not in machine and _same_path(str(want[k])) != _same_path(str(got[k]))
    }
    assert not changed, f"{tool}: settings start differently (1.4, 1.5): {changed}"
