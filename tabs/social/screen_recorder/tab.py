"""Screen Recorder: the page itself - made from its parts."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.social.screen_recorder.shared import NO_AUDIO
from tabs.social.screen_recorder.studio import StudioPart
from tabs.widgets import scroll_body


class ScreenRecorderTab(StudioPart):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.record_proc = None
        self.output_path = ""
        self.selected_region = None  # (x, y, w, h) - screen area
        self._window_rect = None  # picked window bounds
        self._recording = False
        self._rec_counter = 0  # increments each recording for {counter} token
        self._hotkey_active = False

        # ── Advanced recording variables ──────────────────────────────────────
        self.fps_var = tk.StringVar(value="60")
        self.preset_var = tk.StringVar(value="superfast")
        self.crf_var = tk.IntVar(value=18)

        # Dynamic Audio Sources
        self.audio_src1_var = tk.StringVar(value=NO_AUDIO)
        self.audio_src2_var = tk.StringVar(value=NO_AUDIO)
        self.acodec_var = tk.StringVar(value="aac")

        self.container_var = tk.StringVar(value=".mp4")
        self.cursor_var = tk.BooleanVar(value=True)

        # Window-title capture (Advanced mode)
        self.window_title_var = tk.StringVar(value="")  # empty = full screen / region
        self.capture_mode_var = tk.StringVar(value="desktop")  # "desktop" | "window"

        # OBS feature 1 – global hotkey
        self.hotkey_var = tk.StringVar(value="Alt+F9")
        self.hotkey_enabled_var = tk.BooleanVar(value=False)

        # OBS feature 2 – output path / filename template
        _desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        self.out_folder_var = tk.StringVar(value=_desktop)
        self.out_template_var = tk.StringVar(value="StudioCapture_{date}_{time}")

        # OBS feature 3 – auto-stop timer
        self.autostop_var = tk.BooleanVar(value=False)
        self.autostop_hh_var = tk.StringVar(value="00")
        self.autostop_mm_var = tk.StringVar(value="05")
        self.autostop_ss_var = tk.StringVar(value="00")

        self._build_ui()

    # ─────────────────────────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        self.make_header(self, t("tab.screen_recorder"), t("screen_recorder.subtitle"), icon="🖥️")

        # Stop, at the top where it can always be seen: below the tabs (as tall as
        # the Advanced one) it was off the bottom of the window while recording
        ctl_f = tk.Frame(self, bg=CLR["bg"])
        ctl_f.pack(fill="x", padx=px(20), pady=px(8, 0))
        self.btn_stop = tk.Button(
            ctl_f,
            text=t("screen_recorder.stop_recording"),
            font=(UI_FONT, 12, "bold"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            state="disabled",
            width=25,
            command=self._stop,
        )
        self.btn_stop.pack()

        body = scroll_body(self)
        nb_frame = tk.Frame(body, bg=CLR["bg"])
        nb_frame.pack(fill="x", padx=px(20), pady=px(10))

        self.notebook = ttk.Notebook(nb_frame)
        self.notebook.pack(fill="x", expand=True)

        self.tab_express = tk.Frame(self.notebook, bg=CLR["bg"], padx=px(20), pady=px(30))
        self.notebook.add(self.tab_express, text=t("screen_recorder.simple"))
        self._build_express_tab()

        self.tab_studio = tk.Frame(self.notebook, bg=CLR["bg"], padx=px(20), pady=px(15))
        self.notebook.add(self.tab_studio, text=t("screen_recorder.advanced"))
        self._build_studio_tab()

        self.console = self.make_console_block(
            body, height=8, bg=CLR["bg"], padx=px(20), pady=px(5, 20)
        )

    # ─────────────────────────────────────────────────────────────────────────
    #  Express Tab
    # ─────────────────────────────────────────────────────────────────────────
    def _build_express_tab(self) -> None:
        tk.Label(
            self.tab_express,
            text=t("screen_recorder.instant_screen_capture_with_sensible_defaults"),
            font=(UI_FONT, 14, "italic"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(pady=px(0, 20))

        self.btn_start_express = tk.Button(
            self.tab_express,
            text=t("screen_recorder.quick_record_full_screen"),
            font=(UI_FONT, 12, "bold"),
            bg=CLR["red"],
            fg="white",
            height=2,
            width=40,
            cursor="hand2",
            command=self._start_express,
        )
        self.btn_start_express.pack(pady=px(5))

        self.btn_start_express_area = tk.Button(
            self.tab_express,
            text=t("screen_recorder.record_a_specific_area"),
            font=(UI_FONT, 10, "bold"),
            bg=CLR["panel"],
            fg=CLR["accent"],
            height=2,
            width=45,
            cursor="hand2",
            command=self._start_express_area,
        )
        self.btn_start_express_area.pack(pady=px(5))

        self.btn_start_express_window = tk.Button(
            self.tab_express,
            text=t("screen_recorder.record_a_specific_window"),
            font=(UI_FONT, 10, "bold"),
            bg=CLR["panel"],
            fg=CLR["accent"],
            height=2,
            width=45,
            cursor="hand2",
            command=self._start_express_window,
        )
        self.btn_start_express_window.pack(pady=px(5))

        tk.Label(
            self.tab_express,
            text=t("screen_recorder.30fps_x264_ultrafast_output_saved_to_desktop"),
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(pady=px(15, 0))

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py; tabs/kit/contracts.py HasHotkeys)."""
        return {
            "start_stop": self._hotkey_triggered,
        }

    def on_app_closing(self) -> None:
        """The app is quitting: finish the recording's file properly."""
        self._stop_hotkey_listener()
        rec = self.record_proc
        if rec is not None and rec.running():
            rec.stop(timeout=8)
