"""WebM Maker: the page itself - made from its parts."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core.i18n import t, t_or
from core.ops import webm
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit.time_fields import RangePicker
from tabs.social.webm_maker.advanced import AdvancedPart
from tabs.widgets import FileRow, save_section, scroll_body


class WebMTab(AdvancedPart):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        # Source metadata (populated when a file is chosen, typed, dropped…)
        self._src_path = ""
        self._src_w = 0
        self._src_h = 0
        self._src_dur = 0.0
        self._src_fps = 0.0
        self._src_pixfmt = ""
        self._src_has_audio = False
        self._aspect = 1.0
        self._lock_updating = False  # prevents slider feedback loops
        self._task_id = None
        self._build_ui()

    # ═════════════════════════════════════════════════════════════════════════
    #  UI
    # ═════════════════════════════════════════════════════════════════════════
    def _build_ui(self) -> None:
        self.make_header(self, t("tab.webm_maker"), t("webm_maker.subtitle"), icon="🌐")
        outer = scroll_body(self)
        self._build_source(outer)
        self._build_settings(outer)
        self._build_output(outer)

    def _build_source(self, outer: tk.Frame) -> None:
        """The source file and what it is."""
        src_lf = tk.LabelFrame(outer, text=t("section.source_file"), padx=px(14), pady=px(8))
        src_lf.pack(fill="x", padx=px(18), pady=px(10, 4))
        self.src_var = tk.StringVar()
        self.src_row = FileRow(
            src_lf, t("webm_maker.input"), self.src_var, on_change=self._source_changed
        )
        self.src_row.pack(fill="x")
        self.src_info_lbl = tk.Label(
            src_lf, text=t("common.no_file_loaded"), fg=CLR["fgdim"], font=(MONO_FONT, 9)
        )
        self.src_info_lbl.pack(anchor="w", pady=px(4, 0))

    def _build_settings(self, outer: tk.Frame) -> None:
        """Simple and Advanced settings, in tabs."""
        self.notebook = ttk.Notebook(outer)
        self.notebook.pack(fill="x", padx=px(18), pady=px(4))
        simple = tk.Frame(self.notebook)
        advanced = tk.Frame(self.notebook)
        self.notebook.add(simple, text=t("webm_maker.simple"))
        self.notebook.add(advanced, text=t("webm_maker.advanced"))
        self._build_simple_tab(simple)
        self._build_advanced_tab(advanced)
        self.notebook.bind("<<NotebookTabChanged>>", lambda _e: self._tab_changed())

    def _build_output(self, outer: tk.Frame) -> None:
        """Where the result goes, the buttons, progress and the log."""
        self.out_row = save_section(
            outer, t("webm_maker.save_as"), ext=".webm", suggest=self._suggest_out
        )
        self.out_var = self.out_row.var

        render_row = tk.Frame(outer)
        render_row.pack(pady=px(8))
        self.btn_render = self.make_render_btn(
            render_row, t("webm_maker.encode_simple"), self._start_render, width=26
        )
        self.btn_render.pack(side="left", padx=px(8))
        self.btn_cancel = tk.Button(
            render_row,
            text=t("webm_maker.cancel"),
            font=(UI_FONT, 10),
            bg=CLR["red"],
            fg="white",
            height=2,
            width=10,
            state="disabled",
            command=self._cancel,
        )
        self.btn_cancel.pack(side="left", padx=px(4))
        self.status_var = tk.StringVar(value=t_or("webm_maker.ready", "Ready."))
        tk.Label(
            outer, textvariable=self.status_var, fg=CLR["accent"], font=(UI_FONT, 10, "bold")
        ).pack()
        self.progress = ttk.Progressbar(outer, mode="determinate", length=px(600), maximum=100)
        self.progress.pack(pady=px(2, 6))
        self.console = self.make_console_block(outer, height=9, padx=px(18), pady=px(0, 8))
        self._on_use_source_res_toggle()
        self._update_simple_estimate()

    def _build_simple_tab(self, parent: tk.Misc) -> None:
        prof = tk.LabelFrame(
            parent, text=t("webm_maker.profile_size_audio_max_duration"), padx=px(14), pady=px(8)
        )
        prof.pack(fill="x", padx=px(8), pady=px(8, 4))
        self.simple_profile_var = tk.StringVar(value="6mb_audio")
        for key, label in webm.PROFILE_LABELS.items():
            tk.Radiobutton(
                prof,
                text=label,
                value=key,
                variable=self.simple_profile_var,
                command=self._update_simple_estimate,
            ).pack(anchor="w")
        self.simple_music_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            parent,
            text=t("webm_maker.prioritize_audio_quality_music_mode"),
            variable=self.simple_music_var,
            command=self._update_simple_estimate,
        ).pack(anchor="w", padx=px(14))
        tk.Label(
            parent,
            text=t("webm_maker.boosts_audio_bitrate_video_quality_drops"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(anchor="w", padx=px(14))
        trim = tk.LabelFrame(parent, text=t("webm_maker.trim_optional"), padx=px(14), pady=px(6))
        trim.pack(fill="x", padx=px(8), pady=px(4))
        row = tk.Frame(trim)
        row.pack(fill="x")
        tk.Label(row, text=t("muter.from")).pack(side="left")
        self.simple_trim = RangePicker(
            row,
            end_hint=t_or("hint.empty_to_the_end", "(empty = to the end)"),
            source=lambda: self.src_row.path,
            on_change=self._update_simple_estimate,
        )
        self.simple_trim.pack(side="left", padx=px(4))
        self.simple_est_lbl = tk.Label(
            parent, text="", fg=CLR["accent"], font=(MONO_FONT, 10), justify="left"
        )
        self.simple_est_lbl.pack(anchor="w", padx=px(14), pady=px(4, 8))

    def load_file(self, path: str) -> bool:
        self.src_var.set(path)
        return True
