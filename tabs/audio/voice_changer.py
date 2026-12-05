"""
tabs/audio/voice_changer.py  -  Voice Changer

Chipmunk, deep/anonymous, robot, radio, stadium echo and more - or any
pitch in semitones.  Pitch changes keep the speed (and optionally the
voice's formants) using Rubber Band when available, with the source's real
sample rate otherwise.  Works on audio files and on videos (picture kept), on the whole sound or
only between two times (core/ops/audio_span.py).
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core import ffmpeg as ff
from core.i18n import Labels, t
from core.ops import audio_span
from core.ops import voice as vc
from core.ops.shared import audio_filter_cmd
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.kit.time_fields import RangePicker
from tabs.widgets import FileRow, save_section, scroll_body, surprise_choice

#: how vc.PRESETS is shown (in the current language)
PRESET_LABELS = Labels("voice_changer.presets", {k: v.label for k, v in vc.PRESETS.items()})


class VoiceChangerTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.src_var = tk.StringVar()
        self._info: ff.MediaInfo | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        header = self.make_header(
            self, t("tab.voice_changer"), t("voice_changer.subtitle"), icon="🎙️"
        )
        body = scroll_body(self)
        self.src_row = FileRow(
            body,
            t("webm_maker.input"),
            self.src_var,
            kind="media",
            on_change=lambda p: setattr(self, "_info", ff.try_probe(p)),
        )
        self.src_row.pack(fill="x", padx=px(20), pady=px(10, 4))
        opt = tk.LabelFrame(body, text=t("voice_changer.effect"), padx=px(12), pady=px(8))
        opt.pack(fill="x", padx=px(20), pady=px(4))
        self.preset_var = tk.StringVar(value=PRESET_LABELS["chipmunk"])
        presets = ttk.Combobox(
            opt,
            textvariable=self.preset_var,
            values=list(PRESET_LABELS.values()),
            state="readonly",
            width=32,
        )
        presets.grid(row=0, column=0, sticky="w")
        surprise_choice(header, presets)
        self.semi_var = tk.DoubleVar(value=4)
        tk.Scale(
            opt,
            variable=self.semi_var,
            from_=-12,
            to=12,
            resolution=0.5,
            orient="horizontal",
            length=px(220),
            label=t("voice_changer.custom_pitch_semitones"),
        ).grid(row=1, column=0, sticky="w", pady=px(4))
        self.formant_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            opt,
            text=t("voice_changer.keep_the_voice_s_character_formants_sounds"),
            variable=self.formant_var,
        ).grid(row=2, column=0, sticky="w")
        self._build_span(opt)
        tk.Button(
            opt,
            text=t("voice_changer.preview_12_s"),
            relief="flat",
            cursor="hand2",
            command=self._preview,
        ).grid(row=0, column=1, padx=px(12))
        self.out_row = save_section(
            body,
            t("common.output_file"),
            kind="media",
            suggest=lambda: self.suggest_output(self.src_row.path, "voice"),
        )
        out_lf = self.out_row.master
        tk.Label(
            out_lf,
            text=t("voice_changer.save_as_mp3_wav_flac_m4a_for"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(anchor="w")
        self.btn_render = self.make_render_btn(
            body, t("voice_changer.apply_button"), self._render, width=22
        )
        self.btn_render.pack(pady=px(10))
        self.console = self.make_console_block(body, height=5)

    def _build_span(self, opt: tk.Misc) -> None:
        """Only between two times: the rest keeps the real voice."""
        row = tk.Frame(opt)
        row.grid(row=3, column=0, columnspan=2, sticky="w", pady=px(4, 0))
        self.span_on = tk.BooleanVar(value=False)
        tk.Checkbutton(row, text=t("voice_changer.only_between"), variable=self.span_on).pack(
            side="left"
        )
        self.span = RangePicker(row, start="0", end="", end_hint=t("voice_changer.span_hint"))
        self.span.pack(side="left")

    def _span(self, info: ff.MediaInfo | None) -> tuple[float, float | None] | None:
        """The part to change (None: all of it).  ValueError when the times can't be used."""
        if not self.span_on.get():
            return None
        return self.span.span(info.duration if info else None)

    def chain(self, info: ff.MediaInfo | None, offset: float = 0.0) -> str:
        """The -af for the chosen voice (between the chosen times, moved *offset*
        seconds earlier for a preview that starts there).  ValueError for bad times."""
        key = PRESET_LABELS.code_of(self.preset_var.get(), "chipmunk")
        sr = info.require_audio().sample_rate if info is not None and info.audio else 48000
        af = vc.voice_filter(
            key, float(self.semi_var.get()), sr, self.formant_var.get(), vc.rubberband_available()
        )
        span = self._span(info)
        if span is None:
            return af
        start, end = audio_span.shifted(*span, offset)
        return audio_span.only_between(af, start, end, rate=sr or 48000, tag="vc")

    def _chain_or_say(self, info: ff.MediaInfo | None, offset: float = 0.0) -> str | None:
        """chain(), or None after saying why the times can't be used."""
        try:
            return self.chain(info, offset)
        except ValueError as exc:
            from tkinter import messagebox

            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return None

    def _preview(self) -> None:
        src = self.src_row.path
        info = ff.try_probe(src) if src else None
        start = min(5.0, (info.duration / 3) if info else 0)
        if self.span_on.get():  # from just before the part that changes
            try:
                span = self._span(info)
            except ValueError:
                span = None
            start = max(0.0, span[0] - 1.0) if span else start
        af = self._chain_or_say(info, start)
        if af is not None:
            common.preview_audio(self, src, af, start=start)

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src, need_video=False)
        if info is None:
            return
        if not info.has_audio:
            from tkinter import messagebox

            messagebox.showwarning(
                t("common.warning"), t("voice_changer.this_file_has_no_audio"), parent=self
            )
            return
        out = common.output_for(self, self.out_row, src, "voice")
        if not out:
            return
        af = self._chain_or_say(info)
        if af is None:
            return
        cmd = audio_filter_cmd(src, af, out, info)
        self.log(
            self.console, t("voice_changer.effect_preset_var", preset_var=self.preset_var.get())
        )
        self.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self.btn_render,
            duration=info.duration or None,
            output=out,
            inputs=[src],
            name="Voice Changer",
        )
