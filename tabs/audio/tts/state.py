"""TTS Voice-Over: what the page's parts share."""

from __future__ import annotations

import tkinter as tk

from core import proc as _proc
from core.ops import voiceover as vo
from tabs.base_tab import BaseTab
from tabs.kit.time_fields import MomentPicker
from tabs.kit.widgets import ChoiceBox


class VoiceOverState(BaseTab):
    """The widgets and settings more than one part of the page uses.

    Each is made by one part and read by others; declaring them here gives
    every part their types."""

    _btn_play: tk.Button
    _btn_stop: tk.Button
    _engine_note: tk.Label
    _engine_var: tk.StringVar
    _gen_status: tk.Label
    _player_file_lbl: tk.Label
    _player_path: str
    _player_proc: _proc.Popen[bytes] | None
    _player_time_lbl: tk.Label
    _player_timer: str | None
    _stats_lbl: tk.Label
    _tts_audio_path: str
    _vid_path: str
    _video_lf: tk.LabelFrame
    _voice_desc_lbl: tk.Label
    audio_fmt: ChoiceBox[vo.SpeechFormat]
    btn_render: tk.Button
    console: tk.Text
    mix_mode_var: tk.StringVar
    mode_var: tk.StringVar
    normalise_var: tk.BooleanVar
    orig_vol_var: tk.DoubleVar
    out_var: tk.StringVar
    pad_after_var: tk.StringVar
    pad_before_var: tk.StringVar
    pitch_var: tk.IntVar
    preset_var: tk.StringVar
    rate_var: tk.IntVar
    srt_var: tk.BooleanVar
    text_box: tk.Text
    timestamp: MomentPicker
    vid_fmt: ChoiceBox[vo.VideoOut]
    vid_var: tk.StringVar
    voice_var: tk.StringVar
    vol_var: tk.IntVar
