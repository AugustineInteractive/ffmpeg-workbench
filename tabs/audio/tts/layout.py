"""TTS Voice-Over: the page's sections - engine, text, voice, settings, output, video,
extras and the action buttons."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from core import proc as _proc
from core.i18n import t, t_or
from core.ops import voiceover as vo
from core.scaling import px
from tabs.audio.tts.render import RenderPart
from tabs.audio.tts.shared import (
    EDGE_TTS_OK,
    SPEECH_FORMATS,
    STYLE_PRESETS,
    VOICE_DESCS,
    VOICE_NAMES,
    engine_edge,
    engine_system,
)
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit.time_fields import MomentPicker
from tabs.kit.tktyped import linked_scrollbar, on_write, set_enabled
from tabs.kit.widgets import ChoiceBox
from tabs.widgets import SaveRow


class LayoutPart(RenderPart):
    """TTS Voice-Over: the page's sections - engine, text, voice, settings, output, video,"""

    # ── Engine banner ─────────────────────────────────────────────────────
    def _build_engine_banner(self) -> None:
        engines = [e for e in (engine_edge() if EDGE_TTS_OK else "", engine_system()) if e]
        ok = bool(engines)
        banner = tk.Frame(self, bg="#1A2A1A" if ok else "#2A1A1A", pady=px(4))
        banner.pack(fill="x")
        self._engine_var = tk.StringVar(value=engines[0] if engines else "")
        if not ok:
            tk.Label(
                banner,
                text=t("tts.no_voice_engine_available_the_online_voices"),
                bg=banner["bg"],
                fg="#EF9A9A",
                font=(UI_FONT, 9),
            ).pack(side="left", padx=px(16))
            return
        tk.Label(
            banner, text=t("tts.voice_engine"), bg=banner["bg"], fg=CLR["fgdim"], font=(UI_FONT, 9)
        ).pack(side="left", padx=px(16, 4))
        cb = ttk.Combobox(
            banner, textvariable=self._engine_var, values=engines, state="readonly", width=40
        )
        cb.pack(side="left")
        self._engine_note = tk.Label(
            banner, text="", bg=banner["bg"], fg=CLR["fgdim"], font=(UI_FONT, 9)
        )
        self._engine_note.pack(side="left", padx=px(8))
        cb.bind("<<ComboboxSelected>>", lambda _e: self._engine_changed())
        self.after(50, self._engine_changed)

    # ── Text section ──────────────────────────────────────────────────────
    def _build_text_section(self, parent: tk.Misc) -> None:
        lf = tk.LabelFrame(
            parent, text=f"  📝  {t('tts.script_section')}  ", padx=px(14), pady=px(8)
        )
        lf.pack(fill="x", padx=px(16), pady=px(6))

        # Toolbar
        tb = tk.Frame(lf)
        tb.pack(fill="x", pady=px(0, 4))
        tk.Button(tb, text=t("tts.load_file_button"), command=self._load_text_file).pack(
            side="left", padx=px(2)
        )
        tk.Button(tb, text=t("tts.clear_button"), command=self._clear_text).pack(
            side="left", padx=px(2)
        )
        tk.Button(tb, text=t("tts.paste_button"), command=self._paste_text).pack(
            side="left", padx=px(2)
        )

        self._stats_lbl = tk.Label(tb, text="", fg=CLR["fgdim"], font=(UI_FONT, 9))
        self._stats_lbl.pack(side="right", padx=px(8))

        # Text area
        txt_frame = tk.Frame(lf)
        txt_frame.pack(fill="both", expand=True)
        self.text_box = tk.Text(
            txt_frame,
            height=8,
            wrap="word",
            font=(MONO_FONT, 11),
            relief="sunken",
            bd=px(1),
            undo=True,
        )
        txt_sb = linked_scrollbar(txt_frame, self.text_box)
        self.text_box.pack(side="left", fill="both", expand=True)
        txt_sb.pack(side="right", fill="y")
        # Every change counts (typing, any paste, drag and drop, a loaded file),
        # not just key presses
        self.text_box.bind("<<Modified>>", self._text_modified)

        # Placeholder hint
        self.text_box.insert(
            "1.0",
            "Type or paste your script here…\n\n"
            "Tip: Use punctuation for natural pauses. "
            "Commas = short pause, full stops = longer pause.",
        )
        self.text_box.bind("<FocusIn>", self._clear_placeholder)

    # ── Voice section ─────────────────────────────────────────────────────
    def _build_voice_section(self, parent: tk.Misc) -> None:
        lf = tk.LabelFrame(parent, text=f"  {t('tts.voice_section')}  ", padx=px(14), pady=px(8))
        lf.pack(fill="x", padx=px(16), pady=px(4))

        top = tk.Frame(lf)
        top.pack(fill="x")

        # Voice picker
        tk.Label(
            top, text=t("tts.voice_label"), font=(UI_FONT, 10, "bold"), width=8, anchor="e"
        ).pack(side="left")
        self.voice_var = tk.StringVar(value=VOICE_NAMES[0])
        voice_cb = ttk.Combobox(
            top, textvariable=self.voice_var, values=VOICE_NAMES, state="readonly", width=28
        )
        voice_cb.pack(side="left", padx=px(8))
        voice_cb.bind("<<ComboboxSelected>>", self._on_voice_change)

        # Description label
        self._voice_desc_lbl = tk.Label(
            top, text=VOICE_DESCS[VOICE_NAMES[0]], fg=CLR["fgdim"], font=(UI_FONT, 9), anchor="w"
        )
        self._voice_desc_lbl.pack(side="left", padx=px(8))

        # (Preview voice button is in the player bar below)

        # Style preset
        bottom = tk.Frame(lf)
        bottom.pack(fill="x", pady=px(6, 0))
        tk.Label(
            bottom, text=t("common.preset"), font=(UI_FONT, 10, "bold"), width=8, anchor="e"
        ).pack(side="left")
        self.preset_var = tk.StringVar(value=STYLE_PRESETS.label("Normal"))
        preset_cb = ttk.Combobox(
            bottom,
            textvariable=self.preset_var,
            values=list(STYLE_PRESETS.keys()),
            state="readonly",
            width=22,
        )
        preset_cb.pack(side="left", padx=px(8))
        preset_cb.bind("<<ComboboxSelected>>", self._apply_preset)
        tk.Label(
            bottom,
            text=t("tts.quick_style_presets_apply_rate_pitch_volume_toge"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 9),
        ).pack(side="left", padx=px(4))

    # ── Settings section ──────────────────────────────────────────────────
    def _build_settings_section(self, parent: tk.Misc) -> None:
        lf = tk.LabelFrame(
            parent, text=f"  ⚙  {t('tts.voice_settings_section')}  ", padx=px(14), pady=px(8)
        )
        lf.pack(fill="x", padx=px(16), pady=px(4))

        def _slider_row(
            frame: tk.LabelFrame,
            label: str,
            var: tk.IntVar,
            lo: int,
            hi: int,
            default: int,
            fmt_fn: Callable[[int], str],
            unit: str = "",
        ) -> tk.Scale:
            row = tk.Frame(frame)
            row.pack(fill="x", pady=px(3))
            tk.Label(row, text=label, width=16, anchor="e", font=(UI_FONT, 9)).pack(side="left")
            sl = tk.Scale(
                row,
                variable=var,
                from_=lo,
                to=hi,
                resolution=1,
                orient="horizontal",
                length=px(260),
            )
            sl.pack(side="left", padx=px(6))
            lbl = tk.Label(
                row, text=fmt_fn(default) + unit, width=9, fg=CLR["accent"], font=(MONO_FONT, 9)
            )
            lbl.pack(side="left")
            on_write(var, lambda: lbl.config(text=fmt_fn(var.get()) + unit))
            return sl

        # Rate:   -50 … +100  (percent)
        self.rate_var = tk.IntVar(value=0)
        # Pitch:  -20 … +20   (Hz)
        self.pitch_var = tk.IntVar(value=0)
        # Volume: -50 … +50   (percent)
        self.vol_var = tk.IntVar(value=0)

        def rate_fmt(v: int) -> str:
            return f"+{v}%" if v >= 0 else f"{v}%"

        def pitch_fmt(v: int) -> str:
            return f"+{v}Hz" if v >= 0 else f"{v}Hz"

        def vol_fmt(v: int) -> str:
            return f"+{v}%" if v >= 0 else f"{v}%"

        _slider_row(lf, t("tts.speed_label"), self.rate_var, -50, 100, 0, rate_fmt)
        _slider_row(lf, t("tts.pitch_label"), self.pitch_var, -20, 20, 0, pitch_fmt)
        _slider_row(lf, t("tts.volume_offset_label"), self.vol_var, -50, 50, 0, vol_fmt)

        note = tk.Frame(lf)
        note.pack(fill="x", pady=px(4, 0))
        tk.Label(
            note,
            text=t("tts.ℹ_rate_and_pitch_only_apply_with_edge_tts"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(anchor="w")

    # ── Output section ────────────────────────────────────────────────────
    def _build_output_section(self, parent: tk.Misc) -> None:
        lf = tk.LabelFrame(
            parent, text=f"  🎧  {t('tts.output_mode_section')}  ", padx=px(14), pady=px(8)
        )
        lf.pack(fill="x", padx=px(16), pady=px(4))

        self.mode_var = tk.StringVar(value="standalone")
        mode_row = tk.Frame(lf)
        mode_row.pack(fill="x")
        tk.Radiobutton(
            mode_row,
            text=t("tts.standalone_option"),
            variable=self.mode_var,
            value="standalone",
            command=self._on_mode_change,
            font=(UI_FONT, 10),
        ).pack(side="left", padx=px(12))
        tk.Radiobutton(
            mode_row,
            text=t("tts.burn_into_video_option"),
            variable=self.mode_var,
            value="video",
            command=self._on_mode_change,
            font=(UI_FONT, 10),
        ).pack(side="left", padx=px(12))

        # Format picker
        fmt_row = tk.Frame(lf)
        fmt_row.pack(fill="x", pady=px(4))
        tk.Label(fmt_row, text=t("tts.audio_format_label"), width=16, anchor="e").pack(side="left")
        self.audio_fmt = ChoiceBox(fmt_row, SPEECH_FORMATS, vo.SpeechFormat.MP3_320, width=18)
        self.audio_fmt.pack(side="left", padx=px(8))
        self._fmt_row = fmt_row  # the speech on its own: into a video it is always AAC
        on_write(self.mode_var, lambda: set_enabled(self.mode_var.get() != "video", self._fmt_row))

        # Output path
        self.out_var = tk.StringVar()
        SaveRow(lf, t("common.output_file"), self.out_var, kind="media", ext=self._out_ext).pack(
            fill="x", pady=px(4)
        )

    # ── Video section ─────────────────────────────────────────────────────
    def _build_video_section(self, parent: tk.Misc) -> None:
        self._video_lf = tk.LabelFrame(
            parent, text=f"  🎬  {t('tts.video_section')}  ", padx=px(14), pady=px(8)
        )
        # Packed/hidden by _on_mode_change

        vid_row = tk.Frame(self._video_lf)
        vid_row.pack(fill="x", pady=px(2))
        tk.Label(vid_row, text=t("tts.source_video_label"), width=16, anchor="e").pack(side="left")
        self.vid_var = tk.StringVar()
        self._vid_path = ""
        tk.Entry(vid_row, textvariable=self.vid_var, width=52, relief="flat").pack(
            side="left", padx=px(8)
        )
        tk.Button(vid_row, text=t("btn.browse"), command=self._browse_video).pack(side="left")

        # Timestamp
        ts_row = tk.Frame(self._video_lf)
        ts_row.pack(fill="x", pady=px(2))
        tk.Label(ts_row, text=t("tts.insert_at_label"), width=16, anchor="e").pack(side="left")
        self.timestamp = MomentPicker(ts_row, value="0", width=10)
        self.timestamp.pack(side="left", padx=px(8))
        tk.Label(ts_row, text=t("tts.insert_hint"), fg=CLR["fgdim"], font=(UI_FONT, 9)).pack(
            side="left"
        )

        # Mix mode
        mix_row = tk.Frame(self._video_lf)
        mix_row.pack(fill="x", pady=px(2))
        tk.Label(mix_row, text=t("tts.audio_mode_label"), width=16, anchor="e").pack(side="left")
        self.mix_mode_var = tk.StringVar(value="mix")
        tk.Radiobutton(
            mix_row, text=t("tts.mix_option"), variable=self.mix_mode_var, value="mix"
        ).pack(side="left", padx=px(8))
        tk.Radiobutton(
            mix_row, text=t("tts.replace_option"), variable=self.mix_mode_var, value="replace"
        ).pack(side="left", padx=px(8))

        self._build_original_volume()

        # Video output format
        vfmt_row = tk.Frame(self._video_lf)
        vfmt_row.pack(fill="x", pady=px(2))
        tk.Label(vfmt_row, text=t("tts.video_output"), width=16, anchor="e").pack(side="left")
        video_outs = {
            vo.VideoOut.COPY: t_or(
                "tts.copy_video_stream", "Copy video stream  (fast, no re-encode)"
            ),
            vo.VideoOut.CRF18: t("tts.re_encode_h_264_crf_18_high_quality"),
            vo.VideoOut.CRF23: t("tts.re_encode_h_264_crf_23_balanced"),
        }
        self.vid_fmt = ChoiceBox(vfmt_row, video_outs, vo.VideoOut.COPY, width=38)
        self.vid_fmt.pack(side="left", padx=px(8))

    # ── Extras section ────────────────────────────────────────────────────

    def _build_original_volume(self) -> None:
        """The original sound's volume: for mixing only."""
        orig_row = tk.Frame(self._video_lf)
        orig_row.pack(fill="x", pady=px(2))
        tk.Label(orig_row, text=t("tts.orig_vol_label"), width=16, anchor="e").pack(side="left")
        self.orig_vol_var = tk.DoubleVar(value=0.5)
        tk.Scale(
            orig_row,
            variable=self.orig_vol_var,
            from_=0,
            to=1.0,
            resolution=0.05,
            orient="horizontal",
            length=px(180),
        ).pack(side="left", padx=px(8))
        orig_lbl = tk.Label(orig_row, text="50%", fg=CLR["accent"], font=(MONO_FONT, 9), width=6)
        orig_lbl.pack(side="left")
        on_write(
            self.orig_vol_var,
            lambda: orig_lbl.config(text=f"{int(self.orig_vol_var.get() * 100)}%"),
        )
        tk.Label(
            orig_row,
            text=t("tts.original_video_audio_when_mixing"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(side="left", padx=px(6))
        self._orig_row = orig_row  # mixing only: "replace" drops the original sound
        on_write(
            self.mix_mode_var,
            lambda: set_enabled(self.mix_mode_var.get() == "mix", self._orig_row),
        )

    def _build_extras_section(self, parent: tk.Misc) -> None:
        lf = tk.LabelFrame(
            parent, text=f"  {t('tts.extra_options_section')}  ", padx=px(14), pady=px(8)
        )
        lf.pack(fill="x", padx=px(16), pady=px(4))

        row1 = tk.Frame(lf)
        row1.pack(fill="x", pady=px(2))
        self.srt_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            row1,
            text=t("tts.export_srt_subtitle_file_alongside_output"),
            variable=self.srt_var,
            font=(UI_FONT, 10),
        ).pack(side="left")

        row2 = tk.Frame(lf)
        row2.pack(fill="x", pady=px(2))
        self.normalise_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            row2,
            text=t("tts.auto_normalise_tts_audio_to_16_lufs_broadcast_st"),
            variable=self.normalise_var,
            font=(UI_FONT, 10),
        ).pack(side="left")

        row3 = tk.Frame(lf)
        row3.pack(fill="x", pady=px(2))
        tk.Label(row3, text=t("tts.silence_padding")).pack(side="left")
        tk.Label(row3, text=t("tts.before"), fg=CLR["fgdim"]).pack(side="left", padx=px(8, 2))
        self.pad_before_var = tk.StringVar(value="0.0")
        tk.Entry(row3, textvariable=self.pad_before_var, width=5, relief="flat").pack(side="left")
        tk.Label(row3, text=t("tts.s_after"), fg=CLR["fgdim"]).pack(side="left", padx=px(4, 2))
        self.pad_after_var = tk.StringVar(value="0.3")
        tk.Entry(row3, textvariable=self.pad_after_var, width=5, relief="flat").pack(side="left")
        tk.Label(row3, text="s", fg=CLR["fgdim"]).pack(side="left", padx=px(2))
        tk.Label(
            row3,
            text=t("tts.adds_silence_before_after_speech_in_the_output_f"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(side="left", padx=px(8))

    # ── Action buttons ────────────────────────────────────────────────────
    def _build_action_buttons(self, parent: tk.Misc) -> None:
        btn_row = tk.Frame(parent)
        btn_row.pack(pady=px(10, 4), padx=px(16), fill="x")

        tk.Button(
            btn_row,
            text=t("tts.generate_preview_button"),
            bg="#1565C0",
            fg="white",
            font=(UI_FONT, 11),
            width=20,
            command=self._generate_preview,
        ).pack(side="left", padx=px(6))

        tk.Button(
            btn_row,
            text=t("tts.voice_sample"),
            bg="#37474F",
            fg="white",
            font=(UI_FONT, 11),
            width=16,
            command=self._preview_voice,
        ).pack(side="left", padx=px(6))

        self.btn_render = self.make_render_btn(
            btn_row, t("tts.generate_export_button"), self._render, width=26
        )
        self.btn_render.pack(side="left", padx=px(6))

        # Status label for async feedback
        self._gen_status = tk.Label(btn_row, text="", fg=CLR["accent"], font=(UI_FONT, 9))
        self._gen_status.pack(side="left", padx=px(12))

        # ── In-tab player bar ─────────────────────────────────────────────
        player_lf = tk.LabelFrame(
            parent, text=f"  {t('tts.preview_player_section')}  ", padx=px(12), pady=px(6)
        )
        player_lf.pack(fill="x", padx=px(16), pady=px(0, 6))

        ctrl = tk.Frame(player_lf)
        ctrl.pack(fill="x")

        self._btn_play = tk.Button(
            ctrl,
            text=t("tts.play_button"),
            bg="#1B5E20",
            fg="white",
            width=10,
            font=(UI_FONT, 10),
            state="disabled",
            command=self._player_play,
        )
        self._btn_play.pack(side="left", padx=px(4))

        self._btn_stop = tk.Button(
            ctrl,
            text=t("tts.stop_button"),
            bg="#B71C1C",
            fg="white",
            width=10,
            font=(UI_FONT, 10),
            state="disabled",
            command=self._player_stop,
        )
        self._btn_stop.pack(side="left", padx=px(4))

        self._player_time_lbl = tk.Label(
            ctrl, text="--:--", fg=CLR["accent"], font=(MONO_FONT, 10), width=6
        )
        self._player_time_lbl.pack(side="left", padx=px(8))

        self._player_file_lbl = tk.Label(
            ctrl, text=t("tts.no_audio_yet"), fg=CLR["fgdim"], font=(UI_FONT, 9), anchor="w"
        )
        self._player_file_lbl.pack(side="left", padx=px(4), fill="x", expand=True)

        self._player_proc: _proc.Popen[bytes] | None = None  # ffplay subprocess
        self._player_path = ""  # path to currently loaded audio
        self._player_timer: str | None = None  # after() id for clock update

    # ── Console ───────────────────────────────────────────────────────────
    def _build_console_section(self, parent: tk.Misc) -> None:
        self.console = self.make_console_block(parent, height=5, padx=px(16), pady=px(6))
