"""Timeline Editor: what the page's parts share."""

from __future__ import annotations

import tkinter as tk
from typing import Any

from core import timeline as tl
from tabs.base_tab import BaseTab
from tabs.kit.timeline_canvas import TimelineCanvas
from tabs.kit.timeline_inspector import ClipInspector
from tabs.widgets import EncoderPanel, SaveRow


class TimelineState(BaseTab):
    """The widgets and settings more than one part of the page uses.

    Each is made by one part and read by others; declaring them here gives
    every part their types."""

    _autosave_job: str | None
    _clipboard: tl.Clip | None
    _frame_job: str | None
    _photo: tk.PhotoImage | None
    _play_gen: int
    _player: Any
    _redo: list[str]
    _saved: str
    _undo: list[str]
    bin: tk.Listbox
    btn_render: tk.Button
    canvas: TimelineCanvas
    console: tk.Text
    encoder: EncoderPanel
    folder: str
    fps_var: tk.StringVar
    inspector: ClipInspector
    media: list[str]
    name_lbl: tk.Label
    out_row: SaveRow
    path: str
    play_btn: tk.Button
    project: tl.Project
    restore_bar: tk.Frame
    screen: tk.Canvas
    size_var: tk.StringVar
    time_lbl: tk.Label
