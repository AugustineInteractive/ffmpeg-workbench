"""Audio Converter: the format, quality and sample-rate sections."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core.i18n import t
from core.ops import audio_export as ae
from core.scaling import px
from tabs.audio.exporter.export import ExportPart
from tabs.audio.exporter.shared import CHANNEL_LAYOUTS, SAMPLE_RATES
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.widgets import ChoiceBox


class QualityPart(ExportPart):
    """Audio Converter: the format, quality and sample-rate sections."""

    def _build_format_section(self) -> None:
        sec = self.make_section(self._inner, title=t("exporter.section.format"))
        row = tk.Frame(sec, bg=CLR["bg"])
        row.pack(fill="x", pady=px(4))

        tk.Label(
            row,
            text=t("exporter.format_label"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(side="left")
        self.fmt_box = ChoiceBox(
            row,
            {f: ae.FORMAT_LABELS[f.value] for f in ae.FORMATS},
            ae.AudioFormat.MP3,
            width=16,
            on_change=self._on_format_change,
        )
        self.fmt_box.pack(side="left", padx=px(8))

        self._fmt_note = tk.Label(
            row,
            text=t("exporter.lossy_note"),
            font=(UI_FONT, 8, "italic"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        )
        self._fmt_note.pack(side="left", padx=px(8))

    def _build_quality_section(self) -> None:
        self._build_quality_section_qual_sec()
        self._build_quality_section_vbr()
        self._build_quality_compression()

    def _build_quality_section_qual_sec(self) -> None:
        self._qual_sec = self.make_section(self._inner, title=t("exporter.section.quality"))

        # Bitrate mode row
        r0 = tk.Frame(self._qual_sec, bg=CLR["bg"])
        r0.pack(fill="x", pady=px(4))
        tk.Label(
            r0, text=t("exporter.mode_label"), font=(UI_FONT, 9, "bold"), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left")
        self.br_mode_var = tk.StringVar(value="CBR")
        self._rb_cbr = tk.Radiobutton(
            r0,
            text=t("exporter.cbr"),
            variable=self.br_mode_var,
            value="CBR",
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["input_bg"],
            activebackground=CLR["bg"],
            command=self._toggle_br_mode,
        )
        self._rb_cbr.pack(side="left", padx=px(12, 4))
        self._rb_vbr = tk.Radiobutton(
            r0,
            text=t("exporter.vbr"),
            variable=self.br_mode_var,
            value="VBR",
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["input_bg"],
            activebackground=CLR["bg"],
            command=self._toggle_br_mode,
        )
        self._rb_vbr.pack(side="left", padx=px(4))

        # CBR bitrate row
        self._cbr_row = tk.Frame(self._qual_sec, bg=CLR["bg"])
        self._cbr_row.pack(fill="x", pady=px(4))
        tk.Label(
            self._cbr_row,
            text=t("exporter.bitrate_label"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(side="left")
        self.bitrate_var = tk.StringVar(value="320k")
        self._br_cb = ttk.Combobox(
            self._cbr_row,
            textvariable=self.bitrate_var,
            values=list(ae.FORMAT_DEFS[ae.AudioFormat.MP3].bitrates),
            state="readonly",
            width=8,
        )
        self._br_cb.pack(side="left", padx=px(8))

        # VBR quality row
        self._vbr_row = tk.Frame(self._qual_sec, bg=CLR["bg"])
        tk.Label(
            self._vbr_row,
            text=t("exporter.vbr_quality"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(side="left")

    def _build_quality_section_vbr(self) -> None:
        self.vbr_var = tk.IntVar(value=2)
        self._vbr_scale = tk.Scale(
            self._vbr_row,
            from_=0,
            to=9,
            orient="horizontal",
            variable=self.vbr_var,
            length=px(200),
            bg=CLR["bg"],
            fg=CLR["fg"],
            highlightthickness=0,
        )
        self._vbr_scale.pack(side="left", padx=px(8))
        self._vbr_hint = tk.Label(
            self._vbr_row,
            text=t("exporter.0_best_9_smallest"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        )
        self._vbr_hint.pack(side="left", padx=px(4))

        # Lossless bit depth row
        self._depth_row = tk.Frame(self._qual_sec, bg=CLR["bg"])
        tk.Label(
            self._depth_row,
            text=t("exporter.bit_depth"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(side="left")
        self.depth_var = tk.StringVar(value="16-bit")
        self._depth_cb = ttk.Combobox(
            self._depth_row,
            textvariable=self.depth_var,
            values=["16-bit", "24-bit", "32-bit"],
            state="readonly",
            width=12,
        )
        self._depth_cb.pack(side="left", padx=px(8))

        # FLAC compression row
        self._comp_row = tk.Frame(self._qual_sec, bg=CLR["bg"])
        tk.Label(
            self._comp_row,
            text=t("exporter.compression"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(side="left")
        self.comp_var = tk.IntVar(value=5)
        self._comp_scale = tk.Scale(
            self._comp_row,
            from_=0,
            to=12,
            orient="horizontal",
            variable=self.comp_var,
            length=px(200),
            bg=CLR["bg"],
            fg=CLR["fg"],
            highlightthickness=0,
        )

    def _build_quality_compression(self) -> None:
        self._comp_scale.pack(side="left", padx=px(8))
        tk.Label(
            self._comp_row,
            text=t("exporter.compression_hint"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(side="left", padx=px(4))

        # Initial state
        self._toggle_br_mode()

    def _build_sample_section(self) -> None:
        sec = self.make_section(self._inner, title=t("exporter.section.sample"))

        r0 = tk.Frame(sec, bg=CLR["bg"])
        r0.pack(fill="x", pady=px(4))
        tk.Label(
            r0,
            text=t("exporter.sample_rate"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(side="left")
        self.sr_var = tk.StringVar(value="Auto")
        self._sr_cb = ttk.Combobox(
            r0, textvariable=self.sr_var, values=list(SAMPLE_RATES), state="readonly", width=14
        )
        self._sr_cb.pack(side="left", padx=px(8))

        tk.Label(
            r0, text=t("exporter.channels"), font=(UI_FONT, 9, "bold"), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left", padx=px(20, 0))
        self.ch_var = tk.StringVar(value=CHANNEL_LAYOUTS.label("Auto (keep original)"))
        self._ch_cb = ttk.Combobox(
            r0,
            textvariable=self.ch_var,
            values=list(CHANNEL_LAYOUTS),
            state="readonly",
            width=20,
        )
        self._ch_cb.pack(side="left", padx=px(8))
