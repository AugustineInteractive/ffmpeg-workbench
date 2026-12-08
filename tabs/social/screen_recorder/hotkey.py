"""Screen Recorder: the global start/stop hotkey (Windows) and its box."""

from __future__ import annotations

import contextlib
import sys
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk

from core.i18n import t
from core.scaling import px
from core.win_desktop import HOTKEYS, GlobalHotkey
from tabs.base_tab import CLR, UI_FONT
from tabs.social.screen_recorder.panels import Say, section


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
        self._hotkey = GlobalHotkey()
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
        if not self._hotkey.start(key_name, lambda: self._page.after(0, self._pressed)):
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
        self.status.config(
            text=t("screen_recorder.key_name_active", key_name=key_name), fg=CLR["green"]
        )
        self._say(t("screen_recorder.global_hotkey_key_name_registered", key_name=key_name))

    def stop(self) -> None:
        was_active = self._hotkey.stop()
        with contextlib.suppress(tk.TclError):
            self.status.config(text=t("screen_recorder.inactive"), fg=CLR["fgdim"])
        if was_active:
            self._say(t("log.screen_recorder.global_hotkey_unregistered"))
