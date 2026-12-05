"""Screen Recorder: the global start/stop hotkey (Windows) and its box."""

from __future__ import annotations

import contextlib
import ctypes
import ctypes.wintypes
import sys
import threading
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk

from core import tasks
from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.social.screen_recorder.panels import Say, section

#: the keys offered -> (modifiers, virtual key)
HOTKEYS: dict[str, tuple[int, int]] = {
    "Alt+F9": (0x0001, 0x78),  # MOD_ALT,      VK_F9
    "Alt+F10": (0x0001, 0x79),  # MOD_ALT,      VK_F10
    "Ctrl+Alt+R": (0x0003, 0x52),  # MOD_ALT|CTRL, VK_R
}


class HotkeyPanel:
    """Tick to listen for the chosen key anywhere; *pressed* runs on the Tk thread."""

    def __init__(
        self, tab: tk.Misc, page: tk.Misc, say: Say, pressed: Callable[[], object]
    ) -> None:
        self._page = page
        self._say = say
        self._pressed = pressed
        self.key = tk.StringVar(value="Alt+F9")
        self.enabled = tk.BooleanVar(value=False)
        self.active = False
        self._tid: int | None = None
        box = section(tab, "screen_recorder.hotkey_section")
        tk.Checkbutton(
            box,
            text=t("screen_recorder.enable_global_start_stop_hotkey"),
            variable=self.enabled,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["panel"],
            command=self._toggled,
        ).pack(side="left")
        tk.Label(box, text=t("screen_recorder.hotkey"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left", padx=px(20, 4)
        )
        ttk.Combobox(
            box, textvariable=self.key, width=10, state="readonly", values=list(HOTKEYS)
        ).pack(side="left")
        self.status = tk.Label(
            box,
            text=t("screen_recorder.inactive"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        )
        self.status.pack(side="left", padx=px(8))

    def _toggled(self) -> None:
        if self.enabled.get():
            self.start()
        else:
            self.stop()

    def start(self) -> None:
        if sys.platform != "win32":
            messagebox.showinfo(
                t("msg.unsupported_title"), t("msg.hotkeys_windows_only"), parent=self._page
            )
            self.enabled.set(False)
            return
        key_name = self.key.get()
        mod, vk = HOTKEYS.get(key_name, (0x0001, 0x78))
        self.active = True
        result: dict[str, int | bool] = {}
        ready = threading.Event()

        def listen() -> None:
            # The hotkey message is posted to the thread that registered it.
            user32 = ctypes.windll.user32
            result["ok"] = bool(user32.RegisterHotKey(None, 9901, mod | 0x4000, vk))  # MOD_NOREPEAT
            result["tid"] = ctypes.windll.kernel32.GetCurrentThreadId()
            ready.set()
            if not result["ok"]:
                return
            msg = ctypes.wintypes.MSG()
            while self.active and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312 and msg.wParam == 9901:  # WM_HOTKEY
                    self._page.after(0, self._pressed)
            user32.UnregisterHotKey(None, 9901)

        tasks.start_service(listen, name="Hotkey")
        ready.wait(2)
        if not result.get("ok"):
            self.active = False
            messagebox.showerror(
                t("common.error"),
                t(
                    "screen_recorder.could_not_register_key_name_another_application",
                    key_name=key_name,
                ),
                parent=self._page,
            )
            self.enabled.set(False)
            return
        self._tid = int(result["tid"])
        self.status.config(
            text=t("screen_recorder.key_name_active", key_name=key_name), fg=CLR["green"]
        )
        self._say(t("screen_recorder.global_hotkey_key_name_registered", key_name=key_name))

    def stop(self) -> None:
        was_active = self.active
        self.active = False
        if sys.platform == "win32" and self._tid:
            ctypes.windll.user32.PostThreadMessageW(
                self._tid, 0x0012, 0, 0
            )  # WM_QUIT ends GetMessage
            self._tid = None
        with contextlib.suppress(tk.TclError):
            self.status.config(text=t("screen_recorder.inactive"), fg=CLR["fgdim"])
        if was_active:
            self._say(t("log.screen_recorder.global_hotkey_unregistered"))
