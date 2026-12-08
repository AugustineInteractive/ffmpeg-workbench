"""core/win_desktop.py: the Windows-only hotkey and window picking do nothing
(and say so) elsewhere, and offer the keys the Screen Recorder lists."""

from __future__ import annotations

import sys

import pytest

from core import win_desktop


def test_the_keys_offered():
    assert list(win_desktop.HOTKEYS) == ["Alt+F9", "Alt+F10", "Ctrl+Alt+R"]
    assert win_desktop.HOTKEYS["Alt+F9"] == (0x0001, 0x78)


@pytest.mark.skipif(sys.platform == "win32", reason="the real thing on Windows")
def test_elsewhere_nothing_is_registered_or_found():
    key = win_desktop.GlobalHotkey()
    assert key.start("Alt+F9", lambda: None) is False and not key.active
    assert key.stop() is False
    assert win_desktop.window_at(10, 10) == ("", None)
