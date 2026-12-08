"""Hotkeys (core/hotkeys.py, shell/shortcuts.py, Settings > Hotkeys), and the
Behaviour and Storage pages of Settings."""

from __future__ import annotations

import os
import time

import pytest

from core import hotkeys as hk
from core import settings, storage
from core.tools import ToolId


@pytest.fixture(autouse=True)
def _default_keys():
    hk.reset()
    yield
    hk.reset()


def test_the_defaults_never_clash_and_suit_compact_keyboards():
    for action in hk.ACTIONS:
        assert len(action.keys) <= hk.SLOTS
        for key in action.keys:
            assert hk.normalise(key) == key, (action.id, key)
            assert hk.clashes(action.id, key) == [], (action.id, key)
            base = key.rsplit("+", 1)[-1] if key != "+" and not key.endswith("++") else "+"
            assert base not in hk.AWKWARD and not base.startswith("Num "), (action.id, key)


def test_every_action_has_a_name_and_a_real_place():
    for action in hk.ACTIONS:
        if action.id.startswith("go."):
            ToolId(action.id[3:])
            continue
        assert action.id in hk.NAMES, action.id
        if action.scope not in (hk.GLOBAL, hk.TOOLS):
            ToolId(action.scope)
    # every tool can be jumped to
    from core import tools
    from core.tools import Category

    jumps = {a.id for a in hk.ACTIONS if a.id.startswith("go.")}
    for spec in tools.SPECS:
        if spec.category is not Category.HIDDEN and spec.id is not ToolId.SETTINGS:
            assert f"go.{spec.id.value}" in jumps


@pytest.mark.parametrize(
    ("keysym", "state", "key"),
    [
        ("s", 0, "S"),
        ("S", 0x1, "Shift+S"),
        ("s", 0x4, "Ctrl+S"),
        ("S", 0x5, "Ctrl+Shift+S"),
        ("S", 0x2, "S"),  # Caps Lock alone changes nothing
        ("comma", 0x4, "Ctrl+,"),
        ("less", 0x1, "<"),  # Shift+, on most keyboards: the character says it
        ("Left", 0x8 if os.name != "nt" else 0x20000, "Alt+Left"),
        ("ISO_Left_Tab", 0x1, "Shift+Tab"),
        ("KP_1", 0x10, "Num 1"),
        ("F5", 0, "F5"),
        ("Shift_L", 0x1, ""),
        ("Control_R", 0x4, ""),
        ("space", 0, "Space"),
        ("Return", 0x4, "Ctrl+Enter"),
    ],
)
def test_key_presses_are_named_the_way_people_read_them(keysym, state, key):
    assert hk.from_event(keysym, state) == key


def test_typed_names_are_tidied():
    assert hk.normalise("shift+ctrl+s") == "Ctrl+Shift+S"
    assert hk.normalise("ctrl++") == "Ctrl++"
    assert hk.normalise("esc") == "Esc"
    assert hk.normalise("") == ""
    assert hk.is_plain("S") and hk.is_plain("Shift+Left") and hk.is_plain("Space")
    assert not hk.is_plain("Ctrl+S") and not hk.is_plain("F5") and not hk.is_plain("Esc")


def test_changing_a_key_takes_it_from_whatever_had_it():
    assert hk.lookup("Ctrl+O", None) == ["global.open_file"]
    taken = hk.assign("global.quit", 0, "Ctrl+O")
    assert taken == ["global.open_file"]
    assert hk.keys_of("global.open_file") == ()
    assert hk.label("global.quit") == "Ctrl+O"
    # saved, and read back
    hk.forget_cache()
    assert hk.keys_of("global.quit") == ("Ctrl+O",)
    hk.reset("global.open_file")  # its default comes back - and leaves Quit
    assert hk.keys_of("global.open_file") == ("Ctrl+O",)
    assert hk.keys_of("global.quit") == ()
    hk.reset()
    assert hk.keys_of("global.quit") == ("Ctrl+Q",)
    assert settings.Setting[list[str]]("hotkeys", []).get() == []


def test_a_tools_own_keys_repeat_others_and_win_on_its_page():
    # S splits in the Timeline Editor; the same key may do something in another tool
    hk.assign("trimmer.preview_selection", 0, "S")
    assert hk.clashes("trimmer.preview_selection", "S") == []
    # Space: the Timeline Editor's own play first, the tool-wide play after
    assert hk.lookup("Space", ToolId.TIMELINE_EDITOR)[:2] == ["timeline.play", "tools.play"]
    assert hk.lookup("Space", ToolId.QUICK_TRIMMER) == ["tools.play"]
    # but a global key can't be reused by a tool
    assert hk.clashes("timeline.split", "Ctrl+O") == ["global.open_file"]


# ── in the app ────────────────────────────────────────────────────────────────


# ── Behaviour and Storage ─────────────────────────────────────────────────────


def test_storage_empties_only_what_is_safe(tmp_path):
    temp = storage.Place("temp", str(tmp_path / "t"), True)
    os.makedirs(os.path.join(temp.path, "job_old"))
    os.makedirs(os.path.join(temp.path, "job_new"))
    with open(os.path.join(temp.path, "job_old", "a.bin"), "wb") as f:
        f.write(b"x" * 2000)
    old = time.time() - 2 * storage.STALE_SECONDS
    os.utime(os.path.join(temp.path, "job_old"), (old, old))
    assert storage.clear(temp) == 2000
    assert os.listdir(temp.path) == ["job_new"]  # maybe in use
    models = storage.Place("models", str(tmp_path / "m"), False)
    os.makedirs(models.path)
    for name, size in (("small.bin", 10), ("big.bin", 500)):
        with open(os.path.join(models.path, name), "wb") as f:
            f.write(b"x" * size)
    assert storage.clear(models) == 0  # one at a time only
    assert storage.items(models) == [("big.bin", 500), ("small.bin", 10)]
    assert storage.remove_item(models, "../../big.bin") == 500  # never outside the folder
    assert storage.human(1536) == "1.5 KB" and storage.human(12) == "12 B"
