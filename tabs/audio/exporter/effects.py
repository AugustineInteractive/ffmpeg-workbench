"""Audio Converter: the trim, effects (fades, normalising, ReplayGain), size and
metadata sections."""

from __future__ import annotations

import tkinter as tk

from core.i18n import t, t_or
from core.ops import audio_export as ae
from core.scaling import px
from tabs.audio.exporter.quality import QualityPart
from tabs.audio.exporter.shared import SizeUnit
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.tktyped import on_write
from tabs.kit.widgets import ChoiceBox


class EffectsPart(QualityPart):
    """Audio Converter: the trim, effects (fades, normalising, ReplayGain), size and"""

    def _build_trim_section(self) -> None:
        sec = self.make_section(self._inner, title=t("exporter.section.trim"))
        row = tk.Frame(sec, bg=CLR["bg"])
        row.pack(fill="x", pady=px(4))

        tk.Label(
            row,
            text=t("exporter.start_label"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(side="left")
        self.trim_start = tk.StringVar(value="")
        tk.Entry(
            row,
            textvariable=self.trim_start,
            width=12,
            relief="flat",
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
            font=(UI_FONT, 9),
        ).pack(side="left", padx=px(4))
        tk.Label(
            row, text=t("exporter.time_hint"), font=(UI_FONT, 8), bg=CLR["bg"], fg=CLR["fgdim"]
        ).pack(side="left", padx=px(0, 16))

        tk.Label(
            row, text=t("exporter.end_label"), font=(UI_FONT, 9, "bold"), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left")
        self.trim_end = tk.StringVar(value="")
        tk.Entry(
            row,
            textvariable=self.trim_end,
            width=12,
            relief="flat",
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
            font=(UI_FONT, 9),
        ).pack(side="left", padx=px(4))
        tk.Label(
            row, text=t("exporter.blank_hint"), font=(UI_FONT, 8), bg=CLR["bg"], fg=CLR["fgdim"]
        ).pack(side="left")

    def _build_effects_section(self) -> None:
        r1, sec = self._build_effects_section_fade_in()
        r3 = self._build_effects_section_norm(r1, sec)
        self._build_effects_section_replay_gain(r3)

    def _build_effects_section_fade_in(self) -> tuple[tk.Frame, tk.LabelFrame]:
        sec = self.make_section(self._inner, title=t("exporter.section.effects"))

        # Fades
        r0 = tk.Frame(sec, bg=CLR["bg"])
        r0.pack(fill="x", pady=px(4))
        tk.Label(
            r0, text=t("exporter.fade_in"), font=(UI_FONT, 9, "bold"), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left")
        self.fade_in = tk.StringVar(value="0")
        tk.Entry(
            r0,
            textvariable=self.fade_in,
            width=6,
            relief="flat",
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
            font=(UI_FONT, 9),
        ).pack(side="left", padx=px(4))
        tk.Label(r0, text=t("exporter.sec"), font=(UI_FONT, 8), bg=CLR["bg"], fg=CLR["fgdim"]).pack(
            side="left", padx=px(0, 16)
        )

        tk.Label(
            r0, text=t("exporter.fade_out"), font=(UI_FONT, 9, "bold"), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left")
        self.fade_out = tk.StringVar(value="0")
        tk.Entry(
            r0,
            textvariable=self.fade_out,
            width=6,
            relief="flat",
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
            font=(UI_FONT, 9),
        ).pack(side="left", padx=px(4))
        tk.Label(r0, text=t("exporter.sec"), font=(UI_FONT, 8), bg=CLR["bg"], fg=CLR["fgdim"]).pack(
            side="left"
        )

        # Volume
        r1 = tk.Frame(sec, bg=CLR["bg"])
        r1.pack(fill="x", pady=px(4))
        tk.Label(
            r1,
            text=t("exporter.volume_adjust"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(side="left")
        self.volume_var = tk.StringVar(value="0")
        tk.Entry(
            r1,
            textvariable=self.volume_var,
            width=6,
            relief="flat",
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
            font=(UI_FONT, 9),
        ).pack(side="left", padx=px(4))
        return r1, sec

    def _build_effects_section_norm(self, r1: tk.Frame, sec: tk.LabelFrame) -> tk.Frame:
        tk.Label(
            r1, text=t("exporter.volume_hint"), font=(UI_FONT, 8), bg=CLR["bg"], fg=CLR["fgdim"]
        ).pack(side="left")

        # Normalization
        r2 = tk.Frame(sec, bg=CLR["bg"])
        r2.pack(fill="x", pady=px(4))
        tk.Label(
            r2, text=t("exporter.normalize"), font=(UI_FONT, 9, "bold"), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left")
        self.norm_box = ChoiceBox(
            r2, {n: ae.NORMALISE_LABELS[n.value] for n in ae.NORMALISE}, ae.Normalise.NONE, width=22
        )
        self.norm_box.pack(side="left", padx=px(8))

        self._norm_opts = tk.Frame(sec, bg=CLR["bg"])
        self._norm_opts.pack(fill="x", pady=px(2))
        tk.Label(
            self._norm_opts,
            text="  " + t("exporter.target_lufs"),
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(side="left")
        self.lufs_var = tk.StringVar(value="-16.0")
        tk.Entry(
            self._norm_opts,
            textvariable=self.lufs_var,
            width=7,
            relief="flat",
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
            font=(UI_FONT, 9),
        ).pack(side="left", padx=px(4))
        tk.Label(
            self._norm_opts,
            text=t("exporter.true_peak"),
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(side="left", padx=px(12, 0))
        self.tp_var = tk.StringVar(value="-1.5")
        tk.Entry(
            self._norm_opts,
            textvariable=self.tp_var,
            width=7,
            relief="flat",
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
            font=(UI_FONT, 9),
        ).pack(side="left", padx=px(4))
        tk.Label(
            self._norm_opts, text="dBTP", font=(UI_FONT, 8), bg=CLR["bg"], fg=CLR["fgdim"]
        ).pack(side="left")

        # Mono mix-down
        r3 = tk.Frame(sec, bg=CLR["bg"])
        r3.pack(fill="x", pady=px(4))
        self.strip_silence_var = tk.BooleanVar(value=False)
        return r3

    def _build_effects_section_replay_gain(self, r3: tk.Frame) -> None:
        tk.Checkbutton(
            r3,
            text=t("exporter.strip_silence"),
            variable=self.strip_silence_var,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["input_bg"],
            activebackground=CLR["bg"],
        ).pack(side="left")

        self.replay_gain_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            r3,
            text=t("exporter.replay_gain"),
            variable=self.replay_gain_var,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["input_bg"],
            activebackground=CLR["bg"],
        ).pack(side="left", padx=px(20, 0))

    def _build_size_section(self) -> None:
        sec = self.make_section(self._inner, title=t("exporter.section.size"))
        row = tk.Frame(sec, bg=CLR["bg"])
        row.pack(fill="x", pady=px(4))
        self._size_row = row

        self.limit_enabled = tk.BooleanVar(value=False)
        tk.Checkbutton(
            row,
            text=t("exporter.target_max_size"),
            variable=self.limit_enabled,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["input_bg"],
            activebackground=CLR["bg"],
        ).pack(side="left")
        on_write(self.limit_enabled, self._sync_size_limit)
        self.max_size_var = tk.StringVar(value="10")
        tk.Entry(
            row,
            textvariable=self.max_size_var,
            width=8,
            relief="flat",
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
            font=(UI_FONT, 9),
        ).pack(side="left", padx=px(4))

        self.size_unit = ChoiceBox(row, {u: u.value for u in SizeUnit}, SizeUnit.MB, width=4)
        self.size_unit.pack(side="left", padx=px(4))
        tk.Label(
            row, text=t("exporter.auto_calc_hint"), font=(UI_FONT, 8), bg=CLR["bg"], fg=CLR["fgdim"]
        ).pack(side="left", padx=px(8))

    def _build_metadata_section(self) -> None:
        sec = self.make_section(self._inner, title=t("exporter.section.metadata"))

        self.meta_vars: dict[str, tk.StringVar] = {}
        fields = [
            (t_or("exporter.title", "Title"), "title", 30),
            (t_or("exporter.artist", "Artist"), "artist", 30),
            (t_or("exporter.album", "Album"), "album", 30),
            (t_or("exporter.genre", "Genre"), "genre", 16),
            (t_or("exporter.year", "Year"), "date", 8),
            (t_or("exporter.track", "Track #"), "track", 6),
            (t_or("exporter.comment", "Comment"), "comment", 40),
        ]

        row = None
        for i, (label, key, w) in enumerate(fields):
            if i % 3 == 0:
                row = tk.Frame(sec, bg=CLR["bg"])
                row.pack(fill="x", pady=px(2))
            var = tk.StringVar(value="")
            self.meta_vars[key] = var
            tk.Label(row, text=label, font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fg"]).pack(
                side="left", padx=px(8, 0)
            )
            tk.Entry(
                row,
                textvariable=var,
                width=w,
                relief="flat",
                bg=CLR["input_bg"],
                fg=CLR["input_fg"],
                insertbackground=CLR["accent"],
                font=(UI_FONT, 9),
            ).pack(side="left", padx=px(4))

        opts_row = tk.Frame(sec, bg=CLR["bg"])
        opts_row.pack(fill="x", pady=px(4))
        self.strip_meta_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            opts_row,
            text=t("exporter.strip_all_meta"),
            variable=self.strip_meta_var,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["input_bg"],
            activebackground=CLR["bg"],
        ).pack(side="left", padx=px(8))
        self.strip_art_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            opts_row,
            text=t("exporter.strip_art"),
            variable=self.strip_art_var,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["input_bg"],
            activebackground=CLR["bg"],
        ).pack(side="left", padx=px(8))
        self.copy_meta_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            opts_row,
            text=t("exporter.copy_meta"),
            variable=self.copy_meta_var,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["input_bg"],
            activebackground=CLR["bg"],
        ).pack(side="left", padx=px(8))
