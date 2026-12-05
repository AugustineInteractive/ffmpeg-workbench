"""Video Downloader: what the page's parts share."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING, Any

from core import proc as _proc
from core.ops import youtube as yto
from tabs.base_tab import BaseTab
from tabs.kit.time_fields import RangePicker
from tabs.kit.widgets import ChoiceBox
from tabs.kit.youtube_login import LoginPanel


class DownloaderState(BaseTab):
    """The widgets and settings more than one part of the page uses.

    Each is made by one part (mostly the layout and options parts) and read
    by others; declaring them here gives every part their types."""

    _abitrate_var: tk.StringVar
    _acodec_var: tk.StringVar
    _active_proc: _proc.Popen[str] | None
    _add_metadata_var: tk.BooleanVar
    _asamplerate_var: tk.StringVar
    _audio_fmt_var: tk.StringVar
    _audio_quality_var: tk.StringVar
    _batch_running: bool
    _batch_tree: ttk.Treeview
    _batch_visible: bool
    _btn_cancel: tk.Button
    _btn_dl: tk.Button
    _btn_fetch: tk.Button
    _btn_preview: tk.Button
    _btn_record: tk.Button
    _auto_audio: bool  # sound only was chosen by the app for a link with no picture
    _burn_subs_var: tk.BooleanVar
    _cancel_requested: bool
    _channel_var: tk.StringVar
    _chapters_data: list[dict[str, Any]]
    _chapters_lb: tk.Listbox
    _container_var: tk.StringVar
    _crf_var: tk.IntVar
    _custom_args_var: tk.StringVar
    _custom_res_var: tk.StringVar
    _dl_mode: tk.StringVar
    _dl_subs_var: tk.BooleanVar
    _dur_var: tk.StringVar
    _embed_chapters_var: tk.BooleanVar
    _embed_metadata_var: tk.BooleanVar
    _embed_subs_var: tk.BooleanVar
    _embed_thumb_var: tk.BooleanVar
    _end_ent: tk.Entry
    _end_var: tk.StringVar
    _filter_var: tk.StringVar
    _format_cb: ttk.Combobox
    _format_options: list[tuple[str, str]]
    _history: list[dict[str, Any]]
    _history_visible: bool
    _last_auto_out: str
    _live_badge: tk.Label
    _live_var: tk.StringVar
    _login: LoginPanel
    _out_var: tk.StringVar
    _password_var: tk.StringVar
    _playlist_var: tk.BooleanVar
    _preset_var: tk.StringVar
    _prog_status_var: tk.StringVar
    _progress: ttk.Progressbar
    _proxy_var: tk.StringVar
    _quality_note: tk.Label
    _ratelimit_var: tk.StringVar
    _record_proc: _proc.Popen[str] | None
    _record_start: float
    _res: ChoiceBox[yto.Resolution]
    _route_banner: tk.Label
    _save_as_var: tk.StringVar
    _sb_action_var: tk.StringVar
    _sb_vars: dict[str, tk.BooleanVar]
    _section: RangePicker
    _settings_nb: ttk.Notebook
    _size_var: tk.StringVar
    _start_after_fetch: bool
    _start_ent: tk.Entry
    _start_var: tk.StringVar
    _sub_auto_var: tk.BooleanVar
    _sub_fmt_var: tk.StringVar
    _sub_lang_cb: ttk.Combobox
    _sub_lang_var: tk.StringVar
    _syncing: bool
    _tab_login: tk.Frame
    _thumb_canvas: tk.Canvas
    _thumb_photo: tk.PhotoImage | None
    _title_var: tk.StringVar
    _trim_var: tk.BooleanVar
    _url_var: tk.StringVar
    _use_aria2c_var: tk.BooleanVar
    _username_var: tk.StringVar
    _vcodec_var: tk.StringVar
    _video_info: dict[str, Any]
    _views_var: tk.StringVar
    console: tk.Text

    if TYPE_CHECKING:  # made by a later part

        def _download(self) -> None: ...
