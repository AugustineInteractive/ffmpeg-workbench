"""Every page is what it was: the widgets it shows and how they're laid out, the
settings a Builder recipe saves, and (for the tools the Builder can host) the FFmpeg
command a sample video gets.  Record them before a refactor, compare after it
(tests/golden_pages.py says how)."""

from __future__ import annotations

import contextlib
import os
import tkinter as tk
from typing import Any

import pytest

import tests.golden_pages as gp

UPDATE = os.environ.get("GOLDEN_UPDATE") == "1"

# what a page shows depends a little on the machine (the encoders its graphics card
# offers, whether Vulkan is there): the snapshots are for refactoring on one machine
pytestmark = pytest.mark.skipif(bool(os.environ.get("CI")), reason="machine-specific snapshots")


def _tools() -> list[Any]:
    from tabs.registry import PAGES

    return list(PAGES)


def _step_kinds() -> list[str]:
    from tabs.builder.catalog import QUICK, STEP_TOOLS

    return [QUICK, *(t.value for t in STEP_TOOLS)]


def _check(name: str, snap: dict[str, Any]) -> None:
    if UPDATE:
        gp.save(name, snap)
        return
    want = gp.load(name)
    if want is None:
        pytest.skip(f"nothing recorded for {name} (GOLDEN_UPDATE=1 records it)")
        return
    for key in sorted(set(want) | set(snap)):
        assert snap.get(key) == want.get(key), f"{name}: {key} changed"


@pytest.mark.gui
@pytest.mark.parametrize("tool", _tools(), ids=str)
def test_page_looks_and_saves_as_before(ui, tool):
    """A fresh page, built in a hidden window the way the Builder hosts one."""
    from tabs.registry import PAGES

    win = tk.Toplevel(ui.app)
    win.withdraw()
    page = PAGES[tool](win)
    try:
        page.pack(fill="both", expand=True)
        ui.wait_idle(timeout=60)
        ui.pump(0.3)
        snap = {"tree": gp.widget_tree(page), "settings": gp.recipe_settings(page)}
        _check(f"page-{tool}", snap)
    finally:
        with contextlib.suppress(Exception):  # a page's own shutdown: the window goes anyway
            page.on_app_closing()
        win.destroy()


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("kind", _step_kinds())
def test_step_command_is_as_before(ui, media, tmp_path, kind):
    """The command a tool queues for a sample video, with its starting settings."""
    from core import ffmpeg as ff
    from tabs.builder.step_mode import StepHost

    host = StepHost(ui.app, kind, str(tmp_path), "g")
    try:
        loaded: list[int] = []
        host.load(media["h264"], lambda: loaded.append(1))
        ui.wait_for(lambda: bool(loaded), 120)
        got: list[tuple[Any, str]] = []
        host.capture(lambda c, msg: got.append((c, msg)), quiet=True)
        ui.wait_for(lambda: bool(got), 120)
        found, message = got[0]
        names = {
            media["h264"]: "<input>",
            str(tmp_path): "<work>",
            ff.ffmpeg_path(): "ffmpeg",
            ff.ffprobe_path(): "ffprobe",
        }
        if found is None:
            snap: dict[str, Any] = {"said": message}
        elif found.cmds:
            snap = {"cmds": [gp.normalise_command(c, names) for c in found.cmds]}
        else:
            snap = {"python_job": found.name}
        _check(f"step-{kind}", snap)
    finally:
        host.destroy()
