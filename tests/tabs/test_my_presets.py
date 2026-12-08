"""★ My presets: every tool can keep its settings under a name, put them back,
order them, and save/open job files; a tool's own preset drop-down lists them."""

from __future__ import annotations

import json
import tkinter as tk

import pytest

from core import user_presets as up
from core.tools import ToolId


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "my_presets.json"
    monkeypatch.setattr(up, "store_path", lambda: str(path))
    return path


def _menu(page):
    from tabs.kit.my_presets import MENUS

    return next((MENUS[str(w)] for w in _walk(page) if str(w) in MENUS), None)


def _walk(w):
    for c in w.winfo_children():
        yield c
        yield from _walk(c)


@pytest.mark.gui
def test_every_tool_has_the_menu(ui):
    from tabs.kit.my_presets import NOT_TOOLS

    missing = []
    for tool in ToolId:
        page = ui.open(tool)
        ui.pump(0.05)
        menu = _menu(page)
        shown = menu is not None and menu.button.winfo_manager() == "pack"
        if tool.value in NOT_TOOLS:
            assert not shown, tool
        elif not shown:
            missing.append(tool.value)
    assert not missing, missing


@pytest.mark.gui
def test_save_choose_and_order(ui, store, monkeypatch):
    from tabs.kit import my_presets as mp
    from tabs.kit import settings_capture as sc

    page = ui.open(ToolId.UNIVERSAL_DOWNSIZER)
    ui.pump(0.05)
    found = sc.variables(page)
    name, var = next((k, v) for k, v in found.items() if isinstance(v, tk.StringVar))
    before = var.get()
    var.set("my special value")
    monkeypatch.setattr(mp.simpledialog, "askstring", lambda *a, **k: "Under 3 MB, no sound")
    preset = mp.save_as_preset(page)
    assert preset is not None and preset.settings["vars"][name] == "my special value"
    var.set(before)
    mp.apply(page, preset)
    assert var.get() == "my special value"
    saved = json.loads(store.read_text())["tools"][ToolId.UNIVERSAL_DOWNSIZER.value]
    assert saved[0]["name"] == "Under 3 MB, no sound"
    menu = _menu(page)
    assert menu is not None
    menu.fill()
    end = menu.menu.index("end")
    assert end is not None
    labels = [menu.menu.entrycget(i, "label") for i in range(end + 1)
              if menu.menu.type(i) == "command"]  # fmt: skip
    assert "Under 3 MB, no sound" in labels


@pytest.mark.gui
def test_a_tools_own_dropdown_lists_them(ui, store):
    from tabs.kit import my_presets as mp
    from tabs.kit import settings_capture as sc

    page = ui.open(ToolId.LOUDNESS_NORMALIZER)
    ui.pump(0.05)
    combos = mp.preset_dropdowns(page)
    assert combos, "the loudness page has a preset drop-down"
    combo = combos[0]
    tool = mp.tool_key(page)
    up.save(tool, "Podcast loud", sc.snapshot(page))
    for refresh in mp._JOINED[str(page)]:
        refresh()
    assert mp.MINE + "Podcast loud" in combo.cget("values")
    combo.set(mp.MINE + "Podcast loud")
    combo.event_generate("<<ComboboxSelected>>")
    ui.pump(0.05)
    assert combo.get() == mp.MINE + "Podcast loud"


@pytest.mark.gui
def test_job_file_round_trip(ui, store, tmp_path, monkeypatch):
    from tabs.kit import dialogs
    from tabs.kit import my_presets as mp
    from tabs.kit import settings_capture as sc

    page = ui.open(ToolId.UNIVERSAL_DOWNSIZER)
    ui.pump(0.05)
    job_path = tmp_path / "small.ffwjob"
    monkeypatch.setattr(dialogs, "ask_save", lambda *a, **k: str(job_path))
    assert mp.save_job_file(page) == str(job_path)
    job = up.read_job(str(job_path))
    assert job.tool == ToolId.UNIVERSAL_DOWNSIZER.value
    assert job.settings == up.normalise(sc.snapshot(page))
    assert mp.open_job_file(page, str(job_path))


def test_encoder_speed_lists_are_not_preset_lists():
    from tabs.kit.my_presets import is_speed_list

    assert is_speed_list(["ultrafast", "superfast", "veryfast", "faster", "fast", "medium"])
    assert is_speed_list(["fast (smaller)", "medium (default)", "slow"])
    assert not is_speed_list(["Standard (YouTube)", "Podcast", "Strong ducking"])
    assert not is_speed_list([])


@pytest.mark.gui
def test_speed_lists_get_no_presets_of_mine(ui):
    from tabs.kit import my_presets as mp

    for tool in (ToolId.SCREEN_RECORDER, ToolId.ENCODE_QUEUE, ToolId.BATCH_PROCESSOR):
        page = ui.open(tool)
        ui.pump(0.05)
        for combo in mp.preset_dropdowns(page):
            assert not mp.is_speed_list([str(v) for v in combo.cget("values")]), tool
