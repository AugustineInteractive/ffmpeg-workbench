"""WebM Maker: what the page's parts share."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from tabs.base_tab import BaseTab
from tabs.kit.time_fields import RangePicker
from tabs.kit.widgets import ChoiceBox
from tabs.social.webm_maker.shared import PixFmt
from tabs.widgets import FileRow, SaveRow


class WebMState(BaseTab):
    """The widgets and settings more than one part of the page uses.

    Each is made by one part and read by others; declaring them here gives
    every part their types."""

    _aspect: float
    _lock_updating: bool
    _res_preset_btns: list[tk.Button]
    _res_preset_label: tk.Label
    _src_dur: float
    _src_fps: float
    _src_h: int
    _src_has_audio: bool
    _src_path: str
    _src_pixfmt: str
    _src_w: int
    _task_id: str | None
    audio_br_cb: ttk.Combobox
    audio_br_var: tk.StringVar
    audio_codec_var: tk.StringVar
    btn_cancel: tk.Button
    btn_render: tk.Button
    budget_lbl: tk.Label
    codec_var: tk.StringVar
    console: tk.Text
    crf_controls: tk.Frame
    crf_var: tk.IntVar
    fps_var: tk.StringVar
    h_entry: tk.Entry
    h_slider: tk.Scale
    lock_ar_cb: tk.Checkbutton
    lock_ar_var: tk.BooleanVar
    loop_var: tk.BooleanVar
    notebook: ttk.Notebook
    out_row: SaveRow
    pixfmt: ChoiceBox[PixFmt]
    progress: ttk.Progressbar
    quality_var: tk.StringVar
    res_h_entry_var: tk.StringVar
    res_h_var: tk.IntVar
    res_w_entry_var: tk.StringVar
    res_w_var: tk.IntVar
    rowmt_var: tk.BooleanVar
    simple_est_lbl: tk.Label
    simple_music_var: tk.BooleanVar
    simple_profile_var: tk.StringVar
    simple_trim: RangePicker
    size_controls: tk.Frame
    size_limit_enabled_var: tk.BooleanVar
    size_limit_var: tk.StringVar
    src_info_lbl: tk.Label
    src_row: FileRow
    status_var: tk.StringVar
    strip_meta_var: tk.BooleanVar
    tile_col_var: tk.StringVar
    trim: RangePicker
    twopass_var: tk.BooleanVar
    use_source_res_var: tk.BooleanVar
    vp9_extra_widgets: list[tk.Frame]
    w_entry: tk.Entry
    w_slider: tk.Scale
