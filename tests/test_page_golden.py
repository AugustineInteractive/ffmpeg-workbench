"""Every page is what it was: the widgets it shows and how they're laid out, the
settings a Builder recipe saves, and (for the tools the Builder can host) the FFmpeg
command a sample video gets.  Record them before a refactor, compare after it
(tests/golden_pages.py says how)."""

from __future__ import annotations

import contextlib
import os
import sys
import tkinter as tk
from typing import Any

import pytest

import tests.golden_pages as gp

UPDATE = os.environ.get("GOLDEN_UPDATE") == "1"

# what a page shows depends on what ran before it (a timeline autosave, queued
# jobs): the snapshots run on their own, with GOLDEN=1 (CI does, on Linux)
pytestmark = pytest.mark.skipif(
    not (UPDATE or os.environ.get("GOLDEN") == "1"), reason="run on its own with GOLDEN=1"
)


@pytest.fixture(autouse=True)
def same_machine_everywhere(monkeypatch):
    """What a page shows about this machine - its graphics card's encoders and decoding, Vulkan,
    the upscalers, the AI pack and separator, its processor cores, browsers, sound
    devices, network addresses, voices and FluidSynth - as on a plain machine with
    none of them, so the snapshots are the same here and on CI."""
    from core import (
        browsers,
        capabilities,
        encoders,
        hardware,
        midi,
        network,
        packs,
        recorder,
        upscale,
    )
    from core import tts as tts_core
    from tabs.audio.laugh_track import panels as laugh_panels
    from tabs.audio.laugh_track import tab as laugh_tab

    real_get, real_peek = capabilities.get, capabilities.peek
    plain = {"vulkan": False, "optical_flow": False, "hw_decode": []}
    monkeypatch.setattr(encoders, "hw_available", lambda *_a, **_k: {})
    monkeypatch.setattr(encoders, "hw_known", lambda *_a, **_k: True)
    monkeypatch.setattr(encoders, "working_hw_kinds", lambda *_a, **_k: [])
    monkeypatch.setattr(
        capabilities, "get", lambda name: plain[name] if name in plain else real_get(name)
    )
    monkeypatch.setattr(
        capabilities,
        "peek",
        lambda name, default=None: plain[name] if name in plain else real_peek(name, default),
    )
    monkeypatch.setattr(hardware, "detect_gpu", lambda: "")
    monkeypatch.setattr(upscale, "available", lambda: [])
    monkeypatch.setattr(packs, "available", lambda *_a, **_k: False)
    monkeypatch.setattr(laugh_panels, "detect_gpu", lambda: "")
    for module in (laugh_panels, laugh_tab):
        monkeypatch.setattr(module, "find_separator", lambda: None)
    monkeypatch.setattr(os, "cpu_count", lambda: 8)
    for module, name, fake in (
        (browsers, "find", lambda *_a, **_k: []),
        (midi, "find_fluidsynth", lambda: None),
        (recorder, "audio_sources", lambda: []),
        (network, "local_addresses", lambda: []),
        (
            recorder,
            "session",
            lambda: "x11",
        ),  # a Wayland desktop greys out the Screen Recorder's choices
        (tts_core, "edge_available", lambda: False),
        (tts_core, "system_engine_label", lambda: ""),
    ):
        _everywhere(monkeypatch, module, name, fake)
    for name, value in (("EDGE_TTS_OK", False), ("SYSTEM_TTS", "")):  # read once, on import
        for module in list(sys.modules.values()):
            if getattr(module, "__name__", "").startswith("tabs.audio.tts") and hasattr(
                module, name
            ):
                monkeypatch.setattr(module, name, value)


def _everywhere(monkeypatch: Any, module: Any, name: str, fake: Any) -> None:
    """*module.name* is *fake*, also where a page imported it by name already."""
    real = getattr(module, name)
    monkeypatch.setattr(module, name, fake)
    for other in list(sys.modules.values()):
        if (
            getattr(other, "__name__", "").startswith("tabs.")
            and getattr(other, name, None) is real
        ):
            monkeypatch.setattr(other, name, fake)


def _tools() -> list[Any]:
    from tabs.registry import PAGES

    return list(PAGES)


def _step_kinds() -> list[str]:
    from tabs.builder.catalog import QUICK, STEP_TOOLS

    return [QUICK, *(t.value for t in STEP_TOOLS)]


def _check(name: str, snap: dict[str, Any], *, by_name: bool = True) -> None:
    """*by_name* False: the settings only need the same values (a page no recipe
    saves may rename its own)."""
    if UPDATE:
        gp.save(name, snap)
        return
    want = gp.load(name)
    if want is None:
        pytest.skip(f"nothing recorded for {name} (GOLDEN_UPDATE=1 records it)")
        return
    if not by_name and "settings" in want:
        want = {**want, "settings": sorted(repr(v) for v in want["settings"].values())}
        snap = {**snap, "settings": sorted(repr(v) for v in snap["settings"].values())}
    for key in sorted(set(want) | set(snap)):
        assert snap.get(key) == want.get(key), f"{name}: {key} changed\n" + _diff(
            want.get(key), snap.get(key)
        )


def _diff(want: Any, got: Any, lines: int = 60) -> str:
    """The first *lines* of how *got* differs from *want*, as indented JSON."""
    import difflib
    import json

    a = json.dumps(want, indent=1, ensure_ascii=False, sort_keys=True).splitlines()
    b = json.dumps(got, indent=1, ensure_ascii=False, sort_keys=True).splitlines()
    return "\n".join(list(difflib.unified_diff(a, b, "recorded", "now", n=2, lineterm=""))[:lines])


def _is_step(tool: object) -> bool:
    from tabs.builder.catalog import STEP_TOOLS

    return tool in STEP_TOOLS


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
        _check(f"page-{tool}", snap, by_name=_is_step(tool))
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


#: the Builder's Quick adjustments, one section at a time (and all at once), with
#: settings away from their defaults - by the names a recipe saves them under
_QUICK: dict[str, dict[str, object]] = {
    "trim": {"_sec_trim.enabled": True, "_trim_range.start.var": "1", "_trim_range.end.var": "3.5"},
    "scale": {"_sec_scale.enabled": True, "_scale_w": "854", "_scale_h": "480", "_scale_pad": True},
    "fps": {"_sec_fps.enabled": True, "_fps_val": "24"},
    "rotate": {"_sec_rotate.enabled": True, "_rotate_val": "90", "_flip_h": True},
    "speed": {"_sec_speed.enabled": True, "_speed_val": "1.25", "_speed_pitch": False},
    "colour": {
        "_sec_colour.enabled": True,
        "_bri": "0.1",
        "_con": "1.2",
        "_sat": "1.3",
        "_gam": "0.9",
        "_hue": "15",
    },
    "denoise": {"_sec_denoise.enabled": True, "_denoise_str": "Strong"},
    "sharpen": {"_sec_sharpen.enabled": True, "_sharp_lx": "7", "_sharp_la": "1.5"},
    "audio": {
        "_sec_audio.enabled": True,
        "_vol_en": True,
        "_vol_val": "0.8",
        "_norm_en": True,
        "_norm_lufs": "-16",
    },
    "text": {
        "_sec_text.enabled": True,
        "_text_val": "Hello",
        "_text_size": "36",
        "_text_colour": "yellow",
        "_text_shown.start.var": "1",
        "_text_shown.end.var": "3",
    },
    "fade": {
        "_sec_fade.enabled": True,
        "_fi_en": True,
        "_fi_dur": "1",
        "_fo_en": True,
        "_fo_dur": "1.5",
        "_fade_audio": False,
    },
}
_QUICK["all"] = {k: v for values in _QUICK.values() for k, v in values.items()}


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("section", list(_QUICK))
def test_quick_adjustments_are_as_before(ui, media, tmp_path, section):
    """Quick adjustments' look, the names its settings are saved under, and the
    command each section (and all of them together) makes."""
    from core import ffmpeg as ff
    from tabs.builder.step_mode import StepHost

    host = StepHost(ui.app, "quick", str(tmp_path), "g")
    try:
        loaded: list[int] = []
        host.load(media["h264"], lambda: loaded.append(1))
        ui.wait_for(lambda: bool(loaded), 120)
        names = {media["h264"]: "<input>", str(tmp_path): "<work>", ff.ffmpeg_path(): "ffmpeg"}
        if section == "trim":  # once is enough: the page itself
            settings = gp.recipe_settings(host.tab, names)
            _check("quick-page", {"tree": gp.widget_tree(host.tab), "settings": settings})
        host.restore({"vars": _QUICK[section]})
        ui.pump(0.3)
        got: list[tuple[Any, str]] = []
        host.capture(lambda c, msg: got.append((c, msg)), quiet=True)
        ui.wait_for(lambda: bool(got), 120)
        found, message = got[0]
        if found is None or not found.cmds:
            snap = {"said": message}
        else:
            snap = {"cmds": [gp.normalise_command(c, names) for c in found.cmds]}
        _check(f"quick-{section}", snap)
    finally:
        host.destroy()
