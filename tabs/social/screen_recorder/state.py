"""Screen Recorder: what the page's parts share."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import ClassVar

from core.recorder import Recording, Region
from tabs.base_tab import BaseTab
from tabs.kit.widgets import ChoiceBox
from tabs.social.screen_recorder.shared import Chroma, RecordCodec


class RecorderState(BaseTab):
    """The widgets and settings more than one part of the page uses.

    Each is made by one part and read by others; declaring them here gives
    every part their types."""

    _hotkey_active: bool
    _recording: bool
    _window_rect: Region | None
    acodec_var: tk.StringVar
    audio_src1_var: tk.StringVar
    audio_src2_var: tk.StringVar
    autostop_hh_var: tk.StringVar
    autostop_mm_var: tk.StringVar
    autostop_ss_var: tk.StringVar
    autostop_var: tk.BooleanVar
    btn_start_express: tk.Button
    btn_start_express_area: tk.Button
    btn_start_express_window: tk.Button
    btn_start_pro: tk.Button
    btn_stop: tk.Button
    capture_mode_var: tk.StringVar
    cb_audio1: ttk.Combobox
    cb_audio2: ttk.Combobox
    chroma: ChoiceBox[Chroma]
    console: tk.Text
    container_var: tk.StringVar
    crf_var: tk.IntVar
    cursor_var: tk.BooleanVar
    fps_var: tk.StringVar
    hotkey_enabled_var: tk.BooleanVar
    hotkey_var: tk.StringVar
    lbl_hotkey_status: tk.Label
    lbl_region: tk.Label
    lbl_window: tk.Label
    notebook: ttk.Notebook
    out_folder_var: tk.StringVar
    out_template_var: tk.StringVar
    output_path: str
    preset_var: tk.StringVar
    record_proc: Recording | None
    region_row: tk.Frame
    selected_region: tuple[int, int, int, int] | None
    tab_studio: tk.Frame
    vcodec: ChoiceBox[RecordCodec]
    window_row: tk.Frame
    window_title_var: tk.StringVar

    # ─────────────────────────────────────────────────────────────────────────
    #  Global hotkey
    # ─────────────────────────────────────────────────────────────────────────
    _HOTKEY_MAP: ClassVar[dict[str, tuple[int, int]]] = {
        "Alt+F9": (0x0001, 0x78),  # MOD_ALT,      VK_F9
        "Alt+F10": (0x0001, 0x79),  # MOD_ALT,      VK_F10
        "Ctrl+Alt+R": (0x0003, 0x52),  # MOD_ALT|CTRL, VK_R
    }
