"""TTS Voice-Over: who speaks - the engine (online or offline), the voice and its
style preset, and the speed, pitch and volume sliders."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from core import tts as tts_core
from core.i18n import t
from core.scaling import px
from tabs.audio.tts.shared import (
    EDGE_TTS_OK,
    STYLE_PRESETS,
    VOICE_DESCS,
    VOICE_IDS,
    VOICE_NAMES,
    engine_edge,
    engine_system,
)
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit.tktyped import on_write


class EngineBanner:
    """The strip under the header: the engines there are, or that there are none."""

    def __init__(self, page: tk.Misc) -> None:
        online = engine_edge() if EDGE_TTS_OK else ""
        engines = [e for e in (online, engine_system()) if e]
        banner = tk.Frame(page, bg="#1A2A1A" if engines else "#2A1A1A", pady=px(4))
        banner.pack(fill="x")
        self.var = tk.StringVar(value=engines[0] if engines else "")
        self.note: tk.Label | None = None
        if not engines:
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
        cb = ttk.Combobox(banner, textvariable=self.var, values=engines, state="readonly", width=40)
        cb.pack(side="left")
        self.note = tk.Label(banner, text="", bg=banner["bg"], fg=CLR["fgdim"], font=(UI_FONT, 9))
        self.note.pack(side="left", padx=px(8))
        cb.bind("<<ComboboxSelected>>", lambda _e: self.changed())
        banner.after(50, self.changed)

    def engine(self) -> str:
        """ "edge" (the online voices) or "system"."""
        return "edge" if self.var.get() == engine_edge() else "system"

    def available(self) -> bool:
        return bool(self.var.get())

    def changed(self) -> None:
        if self.note is None:
            return
        if self.engine() == "edge":
            self.note.config(text=t("tts.needs_internet_uses_the_proxy_from_settings"))
        else:
            self.note.config(text=t("tts.works_offline_the_voice_list_and_pitch"))


class VoicePicker:
    """The voice (with what it sounds like) and a style preset; *apply* puts a
    preset's (rate, pitch, volume) on the sliders."""

    def __init__(self, parent: tk.Misc, apply: Callable[[tuple[int, int, int]], object]) -> None:
        self._apply = apply
        box = tk.LabelFrame(parent, text=f"  {t('tts.voice_section')}  ", padx=px(14), pady=px(8))
        box.pack(fill="x", padx=px(16), pady=px(4))
        top = tk.Frame(box)
        top.pack(fill="x")
        tk.Label(
            top, text=t("tts.voice_label"), font=(UI_FONT, 10, "bold"), width=8, anchor="e"
        ).pack(side="left")
        self.name = tk.StringVar(value=VOICE_NAMES[0])
        voices = ttk.Combobox(
            top, textvariable=self.name, values=VOICE_NAMES, state="readonly", width=28
        )
        voices.pack(side="left", padx=px(8))
        voices.bind("<<ComboboxSelected>>", self._voice_changed)
        self._desc = tk.Label(
            top, text=VOICE_DESCS[VOICE_NAMES[0]], fg=CLR["fgdim"], font=(UI_FONT, 9), anchor="w"
        )
        self._desc.pack(side="left", padx=px(8))
        bottom = tk.Frame(box)
        bottom.pack(fill="x", pady=px(6, 0))
        tk.Label(
            bottom, text=t("common.preset"), font=(UI_FONT, 10, "bold"), width=8, anchor="e"
        ).pack(side="left")
        self.preset = tk.StringVar(value=STYLE_PRESETS.label("Normal"))
        presets = ttk.Combobox(
            bottom,
            textvariable=self.preset,
            values=list(STYLE_PRESETS.keys()),
            state="readonly",
            width=22,
        )
        presets.pack(side="left", padx=px(8))
        presets.bind("<<ComboboxSelected>>", self._preset_picked)
        tk.Label(
            bottom,
            text=t("tts.quick_style_presets_apply_rate_pitch_volume_toge"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 9),
        ).pack(side="left", padx=px(4))

    def _voice_changed(self, *_: object) -> None:
        self._desc.config(text=VOICE_DESCS.get(self.name.get(), ""))

    def _preset_picked(self, *_: object) -> None:
        preset = STYLE_PRESETS.get(self.preset.get(), {})
        if preset:
            self._apply(tts_core.preset_offsets(preset))

    def voice_id(self) -> str:
        return VOICE_IDS.get(self.name.get(), "en-US-BrianMultilingualNeural")

    def short_name(self) -> str:
        """The voice's name without what it sounds like ("Brian")."""
        return self.name.get().split("(")[0].strip()


class VoiceSliders:
    """Speed (-50 … +100 %), pitch (-20 … +20 Hz) and volume (-50 … +50 %)."""

    def __init__(self, parent: tk.Misc) -> None:
        box = tk.LabelFrame(
            parent, text=f"  ⚙  {t('tts.voice_settings_section')}  ", padx=px(14), pady=px(8)
        )
        box.pack(fill="x", padx=px(16), pady=px(4))
        self.rate = tk.IntVar(value=0)
        self.pitch = tk.IntVar(value=0)
        self.vol = tk.IntVar(value=0)
        for key, var, lo, hi, unit in (
            ("tts.speed_label", self.rate, -50, 100, "%"),
            ("tts.pitch_label", self.pitch, -20, 20, "Hz"),
            ("tts.volume_offset_label", self.vol, -50, 50, "%"),
        ):
            self._slider(box, t(key), var, (lo, hi), unit)
        note = tk.Frame(box)
        note.pack(fill="x", pady=px(4, 0))
        tk.Label(
            note,
            text=t("tts.ℹ_rate_and_pitch_only_apply_with_edge_tts"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(anchor="w")

    @staticmethod
    def _slider(
        box: tk.LabelFrame, label: str, var: tk.IntVar, span: tuple[int, int], unit: str
    ) -> None:
        line = tk.Frame(box)
        line.pack(fill="x", pady=px(3))
        tk.Label(line, text=label, width=16, anchor="e", font=(UI_FONT, 9)).pack(side="left")
        tk.Scale(
            line,
            variable=var,
            from_=span[0],
            to=span[1],
            resolution=1,
            orient="horizontal",
            length=px(260),
        ).pack(side="left", padx=px(6))
        value = tk.Label(
            line, text=tts_core.signed(0, unit), width=9, fg=CLR["accent"], font=(MONO_FONT, 9)
        )
        value.pack(side="left")
        on_write(var, lambda: value.config(text=tts_core.signed(var.get(), unit)))

    def apply(self, offsets: tuple[int, int, int]) -> None:
        for var, value in zip((self.rate, self.pitch, self.vol), offsets, strict=True):
            var.set(value)

    def voice(self, engine: str, voice_id: str) -> tts_core.Voice:
        return tts_core.voice(engine, voice_id, self.rate.get(), self.pitch.get(), self.vol.get())
