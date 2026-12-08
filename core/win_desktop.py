"""
core/win_desktop.py - Windows-only desktop helpers the Screen Recorder uses:

* :class:`GlobalHotkey` - a key that works anywhere (even with the app in the
  background), registered with RegisterHotKey on a thread of its own;
* :func:`window_at` - the top-level window under a point on the screen: its
  title and where it is.

Both do nothing (and say so) on other systems.  No window toolkit: the page
passes callbacks, which run on the hotkey's own thread - hand them to the
window's thread (core.ui) before touching anything on screen.
"""

from __future__ import annotations

import ctypes
import sys
import threading
from collections.abc import Callable

from core import tasks

Region = tuple[int, int, int, int]  # x, y, width, height

#: the keys offered -> (modifiers, virtual key)
HOTKEYS: dict[str, tuple[int, int]] = {
    "Alt+F9": (0x0001, 0x78),  # MOD_ALT,      VK_F9
    "Alt+F10": (0x0001, 0x79),  # MOD_ALT,      VK_F10
    "Ctrl+Alt+R": (0x0003, 0x52),  # MOD_ALT|CTRL, VK_R
}

_HOTKEY_ID = 9901
_WM_HOTKEY = 0x0312
_WM_QUIT = 0x0012
_MOD_NOREPEAT = 0x4000


class GlobalHotkey:
    """One global hotkey at a time: :meth:`start` (True when it could be had),
    *pressed* runs on the listening thread each time it's pressed; :meth:`stop`."""

    def __init__(self) -> None:
        self.active = False
        self._tid: int | None = None

    def start(self, key_name: str, pressed: Callable[[], object]) -> bool:
        if sys.platform != "win32":
            return False
        import ctypes.wintypes

        mod, vk = HOTKEYS.get(key_name, (0x0001, 0x78))
        self.active = True
        result: dict[str, int | bool] = {}
        ready = threading.Event()

        def listen() -> None:
            # The hotkey message is posted to the thread that registered it.
            user32 = ctypes.windll.user32
            result["ok"] = bool(user32.RegisterHotKey(None, _HOTKEY_ID, mod | _MOD_NOREPEAT, vk))
            result["tid"] = ctypes.windll.kernel32.GetCurrentThreadId()
            ready.set()
            if not result["ok"]:
                return
            msg = ctypes.wintypes.MSG()
            while self.active and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == _WM_HOTKEY and msg.wParam == _HOTKEY_ID:
                    pressed()
            user32.UnregisterHotKey(None, _HOTKEY_ID)

        tasks.start_service(listen, name="Hotkey")
        ready.wait(2)
        if not result.get("ok"):
            self.active = False
            return False
        self._tid = int(result["tid"])
        return True

    def stop(self) -> bool:
        """Let the key go; whether it was held."""
        was_active = self.active
        self.active = False
        if sys.platform == "win32" and self._tid:
            ctypes.windll.user32.PostThreadMessageW(self._tid, _WM_QUIT, 0, 0)
            self._tid = None
        return was_active


def window_at(sx: int, sy: int) -> tuple[str, Region | None]:
    """The title of the top-level window at screen point (*sx*, *sy*) and its
    bounds (so a recording follows the window even when its title changes);
    ("", None) off Windows or when there's nothing there."""
    if sys.platform != "win32":
        return "", None

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    user32 = ctypes.windll.user32
    ga_root = 2
    hwnd = user32.WindowFromPoint(POINT(sx, sy))
    hwnd = user32.GetAncestor(hwnd, ga_root)
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    rect = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    return buf.value.strip(), ((rect.left, rect.top, w, h) if w > 0 and h > 0 else None)
