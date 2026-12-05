"""Audio Converter: what the page's parts share."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core.ops import audio_export as ae
from tabs.audio.exporter.shared import SizeUnit
from tabs.base_tab import BaseTab
from tabs.kit.widgets import ChoiceBox


class ExporterState(BaseTab):
    """The widgets and settings more than one part of the page uses.

    Each is made by one part and read by others; declaring them here gives
    every part their types."""

    _br_cb: ttk.Combobox
    _cbr_row: tk.Frame
    _comp_row: tk.Frame
    _comp_scale: tk.Scale
    _depth_cb: ttk.Combobox
    _depth_row: tk.Frame
    _fmt_note: tk.Label
    _info_lbl: tk.Label
    _inner: tk.Frame
    _rb_cbr: tk.Radiobutton
    _rb_vbr: tk.Radiobutton
    _vbr_hint: tk.Label
    _vbr_row: tk.Frame
    _vbr_scale: tk.Scale
    bitrate_var: tk.StringVar
    br_mode_var: tk.StringVar
    btn_render: tk.Button
    ch_var: tk.StringVar
    comp_var: tk.IntVar
    console: tk.Text
    copy_meta_var: tk.BooleanVar
    depth_var: tk.StringVar
    fade_in: tk.StringVar
    fade_out: tk.StringVar
    file_path: str
    fmt_box: ChoiceBox[ae.AudioFormat]
    limit_enabled: tk.BooleanVar
    _size_row: tk.Frame
    lufs_var: tk.StringVar
    max_size_var: tk.StringVar
    meta_vars: dict[str, tk.StringVar]
    norm_box: ChoiceBox[ae.Normalise]
    open_folder_var: tk.BooleanVar
    out_var: tk.StringVar
    replay_gain_var: tk.BooleanVar
    size_unit: ChoiceBox[SizeUnit]
    sr_var: tk.StringVar
    src_var: tk.StringVar
    strip_art_var: tk.BooleanVar
    strip_meta_var: tk.BooleanVar
    strip_silence_var: tk.BooleanVar
    tp_var: tk.StringVar
    trim_end: tk.StringVar
    trim_start: tk.StringVar
    vbr_var: tk.IntVar
    volume_var: tk.StringVar
