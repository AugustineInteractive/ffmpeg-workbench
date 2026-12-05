"""WebM Maker: the Advanced tab - size limit, quality, codec, sound, resolution, trim
and the expert options."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core.i18n import t, t_or
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.time_fields import RangePicker
from tabs.kit.tktyped import on_write
from tabs.kit.widgets import ChoiceBox
from tabs.social.webm_maker.render import RenderPart
from tabs.social.webm_maker.shared import (
    AUDIO_BITRATES,
    AUDIO_OPTIONS,
    PIX_FORMATS,
    QUALITY_LABELS,
    PixFmt,
)


class AdvancedPart(RenderPart):
    """WebM Maker: the Advanced tab - size limit, quality, codec, sound, resolution, trim"""

    def _build_advanced_tab(self, parent: tk.Misc) -> None:
        left, right = self._build_advanced_columns(parent)
        crf_row = self._build_size_limit(left)
        self._build_advanced_quality_slider(crf_row)
        self._build_quality_preset(left)
        self._build_codec(left)
        self._build_audio(left)
        h_row, res_lf = self._build_resolution(right)
        self._build_height_and_presets(h_row, res_lf)
        self._build_trim(right)
        ex3, tile_cb, tile_lbl = self._build_extra_options(right)
        self._build_threading_options(ex3, tile_cb, tile_lbl)

    def _build_advanced_columns(self, parent: tk.Misc) -> tuple[tk.Frame, tk.Frame]:
        # ── Two-column layout for the main controls ───────────────────────
        cols = tk.Frame(parent)
        cols.pack(fill="x", padx=px(8), pady=px(4))
        left = tk.Frame(cols)
        left.pack(side="left", fill="both", expand=True, padx=px(0, 6))
        right = tk.Frame(cols)
        right.pack(side="left", fill="both", expand=True, padx=px(6, 0))
        return left, right

    def _build_size_limit(self, left: tk.Frame) -> tk.Frame:
        """Size limit."""
        size_lf = tk.LabelFrame(
            left, text=f"  {t('webm_maker.target_size_section')}  ", padx=px(14), pady=px(10)
        )
        size_lf.pack(fill="x", pady=px(0, 6))

        # Toggle: enable size limit (defaults ON — preserves existing behavior)
        self.size_limit_enabled_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            size_lf,
            text=t("webm_maker.enable_size_limit_checkbox"),
            variable=self.size_limit_enabled_var,
            command=self._on_size_limit_toggle,
        ).pack(anchor="w", pady=px(0, 6))

        # Container holding the size controls (shown only when toggle is ON)
        self.size_controls = tk.Frame(size_lf)
        self.size_controls.pack(fill="x")

        size_row = tk.Frame(self.size_controls)
        size_row.pack(fill="x")
        self.size_limit_var = tk.StringVar(value="8")
        size_entry = tk.Entry(
            size_row,
            textvariable=self.size_limit_var,
            width=7,
            font=(UI_FONT, 14, "bold"),
            justify="center",
        )
        size_entry.pack(side="left")
        tk.Label(size_row, text="MB", font=(UI_FONT, 13)).pack(side="left", padx=px(4))

        # Quick-pick buttons
        quick = tk.Frame(self.size_controls)
        quick.pack(anchor="w", pady=px(6, 0))
        for mb in [4, 8, 10, 25, 50, 100, 200]:
            tk.Button(
                quick,
                text=t("webm_maker.mb_mb", mb=mb),
                width=6,
                bg="#333",
                fg=CLR["fg"],
                font=(UI_FONT, 8),
                command=lambda v=mb: self.size_limit_var.set(str(v)),
            ).pack(side="left", padx=px(2))

        self.budget_lbl = tk.Label(self.size_controls, text="", fg=CLR["fgdim"], font=(UI_FONT, 9))
        self.budget_lbl.pack(anchor="w", pady=px(4, 0))
        # Update budget estimate whenever size or duration changes
        on_write(self.size_limit_var, lambda: self._update_budget_label())

        # CRF override (visible only when size-limit toggle is OFF) ─────────
        # Seeded by the chosen quality preset's crf_hint, but user can override.
        self.crf_controls = tk.Frame(
            size_lf
        )  # NOT packed yet — _on_size_limit_toggle handles visibility
        tk.Label(
            self.crf_controls, text=t("webm_maker.crf_section"), font=(UI_FONT, 10, "bold")
        ).pack(anchor="w")
        crf_row = tk.Frame(self.crf_controls)
        crf_row.pack(fill="x", pady=px(4, 0))
        self.crf_var = tk.IntVar(value=31)  # preset will reseed in _on_quality_change
        return crf_row

    def _build_advanced_quality_slider(self, crf_row: tk.Frame) -> None:
        tk.Scale(
            crf_row,
            variable=self.crf_var,
            from_=0,
            to=63,
            resolution=1,
            orient="horizontal",
            length=px(240),
            command=lambda _v: self._update_budget_label(),
        ).pack(side="left", padx=px(6))
        tk.Entry(crf_row, textvariable=self.crf_var, width=4, justify="center").pack(side="left")
        tk.Label(
            self.crf_controls, text=t("webm_maker.crf_hint"), fg=CLR["fgdim"], font=(UI_FONT, 8)
        ).pack(anchor="w", pady=px(2, 0))

    def _build_quality_preset(self, left: tk.Frame) -> None:
        """Quality preset."""
        qual_lf = tk.LabelFrame(
            left, text=f"  {t('webm_maker.speed_section')}  ", padx=px(14), pady=px(10)
        )
        qual_lf.pack(fill="x", pady=px(0, 6))

        self.quality_var = tk.StringVar(value=QUALITY_LABELS[3])
        qual_cb = ttk.Combobox(
            qual_lf,
            textvariable=self.quality_var,
            values=QUALITY_LABELS,
            state="readonly",
            width=44,
        )
        qual_cb.pack(anchor="w")
        qual_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_quality_change())
        tk.Label(
            qual_lf,
            text=t("webm_maker.lower_quality_faster_encode_higher_quality_very"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(anchor="w", pady=px(4, 0))

    def _build_codec(self, left: tk.Frame) -> None:
        """Codec."""
        codec_lf = tk.LabelFrame(
            left, text=f"  {t('webm_maker.video_codec_section')}  ", padx=px(14), pady=px(10)
        )
        codec_lf.pack(fill="x", pady=px(0, 6))

        self.codec_var = tk.StringVar(value="VP9")
        for label, val in [
            (
                t_or(
                    "webm_maker.vp9_better_compression_recommended",
                    "VP9  (better compression, recommended)",
                ),
                "VP9",
            ),
            (
                t_or(
                    "webm_maker.vp8_wider_legacy_compatibility", "VP8  (wider legacy compatibility)"
                ),
                "VP8",
            ),
        ]:
            tk.Radiobutton(
                codec_lf,
                text=label,
                variable=self.codec_var,
                value=val,
                command=self._on_codec_change,
            ).pack(anchor="w", pady=px(1))

        self.twopass_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            codec_lf, text=t("webm_maker.two_pass_checkbox"), variable=self.twopass_var
        ).pack(anchor="w", pady=px(6, 0))

    def _build_audio(self, left: tk.Frame) -> None:
        """Audio."""
        audio_lf = tk.LabelFrame(
            left, text=f"  {t('webm_maker.audio_section')}  ", padx=px(14), pady=px(10)
        )
        audio_lf.pack(fill="x", pady=px(0, 6))

        self.audio_codec_var = tk.StringVar(
            value=t_or("webm_maker.opus_recommended", "Opus  (recommended)")
        )
        audio_cb = ttk.Combobox(
            audio_lf,
            textvariable=self.audio_codec_var,
            values=list(AUDIO_OPTIONS.keys()),
            state="readonly",
            width=28,
        )
        audio_cb.pack(side="left")
        audio_cb.bind("<<ComboboxSelected>>", self._on_audio_change)

        tk.Label(audio_lf, text=t("webm_maker.bitrate")).pack(side="left", padx=px(12, 0))
        self.audio_br_var = tk.StringVar(value="128k")
        self.audio_br_cb = ttk.Combobox(
            audio_lf,
            textvariable=self.audio_br_var,
            values=AUDIO_BITRATES,
            state="readonly",
            width=7,
        )
        self.audio_br_cb.pack(side="left", padx=px(4))

    def _build_resolution(self, right: tk.Frame) -> tuple[tk.Frame, tk.LabelFrame]:
        """Resolution."""
        res_lf = tk.LabelFrame(
            right, text=f"  {t('webm_maker.output_resolution_section')}  ", padx=px(14), pady=px(10)
        )
        res_lf.pack(fill="x", pady=px(0, 6))

        # "Use source resolution" lock — when checked, all child controls
        # below are disabled and the encoder skips the scale= filter.
        self.use_source_res_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            res_lf,
            text=t("webm_maker.use_source_resolution_checkbox"),
            variable=self.use_source_res_var,
            command=self._on_use_source_res_toggle,
        ).pack(anchor="w", pady=px(0, 4))

        # Lock aspect ratio
        self.lock_ar_var = tk.BooleanVar(value=True)
        self.lock_ar_cb = tk.Checkbutton(
            res_lf, text=t("webm_maker.lock_aspect_ratio"), variable=self.lock_ar_var
        )
        self.lock_ar_cb.pack(anchor="w")

        # Width slider + entry
        # The slider's IntVar drives the encoder. The entry has its own
        # StringVar so typing doesn't ping-pong against the slider on every
        # keystroke. They sync only at commit time (Return / FocusOut).
        w_row = tk.Frame(res_lf)
        w_row.pack(fill="x", pady=px(8, 2))
        tk.Label(w_row, text=t("crop.width_label"), width=7, anchor="e").pack(side="left")
        self.res_w_var = tk.IntVar(value=1920)
        self.res_w_entry_var = tk.StringVar(value="1920")
        self.w_slider = tk.Scale(
            w_row,
            variable=self.res_w_var,
            from_=128,
            to=7680,
            resolution=2,
            orient="horizontal",
            length=px(200),
            command=self._on_w_slider,
        )
        self.w_slider.pack(side="left", padx=px(6))
        vcmd_w = (self.register(self._validate_int_or_empty), "%P")
        self.w_entry = tk.Entry(
            w_row,
            textvariable=self.res_w_entry_var,
            width=6,
            justify="center",
            validate="key",
            validatecommand=vcmd_w,
        )
        self.w_entry.pack(side="left")
        self.w_entry.bind("<Return>", lambda e: self._commit_w_from_entry())
        self.w_entry.bind("<FocusOut>", lambda e: self._commit_w_from_entry())
        # Mirror slider movements into the entry, but only when the entry
        # doesn't currently have focus (avoid stomping on in-progress typing).
        self.res_w_var.trace_add("write", self._mirror_w_to_entry)

        # Height slider + entry — symmetric to width
        h_row = tk.Frame(res_lf)
        h_row.pack(fill="x", pady=px(2, 4))
        return h_row, res_lf

    def _build_height_and_presets(self, h_row: tk.Frame, res_lf: tk.LabelFrame) -> None:
        tk.Label(h_row, text=t("crop.height_label"), width=7, anchor="e").pack(side="left")
        self.res_h_var = tk.IntVar(value=1080)
        self.res_h_entry_var = tk.StringVar(value="1080")
        self.h_slider = tk.Scale(
            h_row,
            variable=self.res_h_var,
            from_=128,
            to=4320,
            resolution=2,
            orient="horizontal",
            length=px(200),
            command=self._on_h_slider,
        )
        self.h_slider.pack(side="left", padx=px(6))
        vcmd_h = (self.register(self._validate_int_or_empty), "%P")
        self.h_entry = tk.Entry(
            h_row,
            textvariable=self.res_h_entry_var,
            width=6,
            justify="center",
            validate="key",
            validatecommand=vcmd_h,
        )
        self.h_entry.pack(side="left")
        self.h_entry.bind("<Return>", lambda e: self._commit_h_from_entry())
        self.h_entry.bind("<FocusOut>", lambda e: self._commit_h_from_entry())
        self.res_h_var.trace_add("write", self._mirror_h_to_entry)

        # Resolution presets
        preset_row = tk.Frame(res_lf)
        preset_row.pack(anchor="w", pady=px(4, 0))
        self._res_preset_label = tk.Label(
            preset_row, text=t("scene_detect.presets_label"), fg=CLR["fgdim"], font=(UI_FONT, 8)
        )
        self._res_preset_label.pack(side="left", padx=px(0, 4))
        self._res_preset_btns: list[tk.Button] = []
        for label, w, h in [
            ("8K", 7680, 4320),
            ("4K", 3840, 2160),
            ("1440p", 2560, 1440),
            ("1080p", 1920, 1080),
            ("720p", 1280, 720),
            ("480p", 854, 480),
            ("360p", 640, 360),
        ]:
            btn = tk.Button(
                preset_row,
                text=label,
                width=5,
                bg="#333",
                fg=CLR["fg"],
                font=(UI_FONT, 7),
                command=lambda ww=w, hh=h: self._apply_res_preset(ww, hh),
            )
            btn.pack(side="left", padx=px(1))
            self._res_preset_btns.append(btn)

    def _build_trim(self, right: tk.Frame) -> None:
        """Trim."""
        trim_lf = tk.LabelFrame(
            right, text=f"  {t('webm_maker.trim_section')}  ", padx=px(14), pady=px(8)
        )
        trim_lf.pack(fill="x", pady=px(0, 6))

        trim_row = tk.Frame(trim_lf)
        trim_row.pack(fill="x")
        tk.Label(trim_row, text=t("muter.from")).pack(side="left")
        self.trim = RangePicker(
            trim_row,
            end_hint=t_or("hint.empty_to_the_end", "(empty = to the end)"),
            source=lambda: self.src_row.path,
        )
        self.trim.pack(side="left", padx=px(4))

    def _build_extra_options(self, right: tk.Frame) -> tuple[tk.Frame, ttk.Combobox, tk.Label]:
        """Extra options."""
        extra_lf = tk.LabelFrame(
            right, text=f"  {t('webm_maker.extra_options_section')}  ", padx=px(14), pady=px(8)
        )
        extra_lf.pack(fill="x", pady=px(0, 6))

        # Row 1
        ex1 = tk.Frame(extra_lf)
        ex1.pack(fill="x", pady=px(2))
        tk.Label(ex1, text=t("webm_maker.fps_label")).pack(side="left")
        self.fps_var = tk.StringVar(value="0")
        ttk.Combobox(
            ex1,
            textvariable=self.fps_var,
            values=["0", "24", "25", "30", "50", "60"],
            width=6,
            state="normal",
        ).pack(side="left", padx=px(4))

        tk.Label(ex1, text=t("webm_maker.pixel_format")).pack(side="left", padx=px(12, 0))
        # "Source" is relabelled with the detected format once a file loads.
        self.pixfmt = ChoiceBox(ex1, PIX_FORMATS, PixFmt.SOURCE, width=22)
        self.pixfmt.pack(side="left", padx=px(4))

        # Row 2
        ex2 = tk.Frame(extra_lf)
        ex2.pack(fill="x", pady=px(2))
        self.strip_meta_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            ex2, text=t("webm_maker.strip_metadata_checkbox"), variable=self.strip_meta_var
        ).pack(side="left")
        self.loop_var = tk.BooleanVar(value=False)
        tk.Checkbutton(ex2, text=t("webm_maker.loop_flag_checkbox"), variable=self.loop_var).pack(
            side="left", padx=px(20)
        )

        # Row 3 - VP9-specific
        ex3 = tk.Frame(extra_lf)
        ex3.pack(fill="x", pady=px(2))

        tile_lbl = tk.Label(ex3, text=t("webm_maker.tile_columns_vp9"))
        tile_lbl.pack(side="left")
        self.tile_col_var = tk.StringVar(value="2")
        tile_cb = ttk.Combobox(
            ex3,
            textvariable=self.tile_col_var,
            values=["0", "1", "2", "3", "4", "6"],
            state="readonly",
            width=4,
        )
        return ex3, tile_cb, tile_lbl

    def _build_threading_options(
        self, ex3: tk.Frame, tile_cb: ttk.Combobox, tile_lbl: tk.Label
    ) -> None:
        tile_cb.pack(side="left", padx=px(4))
        self.add_tooltip(tile_lbl, t("webm_maker.tile_columns_tooltip"))
        self.add_tooltip(tile_cb, t("webm_maker.tile_columns_tooltip"))

        rowmt_lbl = tk.Label(ex3, text=t("webm_maker.row_mt"), fg=CLR["fgdim"])
        rowmt_lbl.pack(side="left", padx=px(10, 0))
        self.rowmt_var = tk.BooleanVar(value=True)
        rowmt_cb = tk.Checkbutton(ex3, variable=self.rowmt_var)
        rowmt_cb.pack(side="left")
        self.add_tooltip(rowmt_lbl, t("webm_maker.row_mt_tooltip"))
        self.add_tooltip(rowmt_cb, t("webm_maker.row_mt_tooltip"))

        self.vp9_extra_widgets = [ex3]  # hide for VP8
