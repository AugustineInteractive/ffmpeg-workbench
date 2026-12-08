"""TTS Voice-Over: who speaks - the engine (online or offline), the voice and its
style preset, and the speed, pitch and volume sliders."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal

from core import tasks
from core import tts as tts_core
from core.i18n import t
from gui.bridge import tidy
from gui.kit.var import IntVar, StringVar
from gui.pages.audio.tts.shared import (
    STYLE_PRESETS,
    VOICE_DESCS,
    VOICE_IDS,
    VOICE_NAMES,
    engine_edge,
    engines,
)


class EngineBanner(QObject):
    """The engines there are (looked for in the background), or that there are none."""

    page_part = True
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.var = StringVar("")
        self._engines: list[str] = []
        self._known = False
        self.var.trace_add("write", lambda *_: self.changed.emit())
        tasks.submit(engines, on_done=self._found, name="TTS engines")

    def _found(self, found: list[str]) -> None:
        self._engines, self._known = list(found), True
        if found and self.var.get() not in found:
            self.var.set(found[0])
        self.changed.emit()

    def engine(self) -> str:
        """ "edge" (the online voices) or "system"."""
        return "edge" if self.var.get() == engine_edge() else "system"

    def available(self) -> bool:
        return bool(self.var.get())

    def _g_engines(self) -> list[str]:
        return list(self._engines)

    def _g_note(self) -> str:
        if not self._known:
            return ""
        if not self._engines:
            return t("tts.no_voice_engine_available_the_online_voices")
        if self.engine() == "edge":
            return t("tts.needs_internet_uses_the_proxy_from_settings")
        return t("tts.works_offline_the_voice_list_and_pitch")

    def _g_none(self) -> bool:
        return self._known and not self._engines

    def _g_var(self) -> QObject:
        return self.var

    choices = Property("QVariantList", _g_engines, notify=changed)  # type: ignore[assignment]
    note = Property(str, _g_note, notify=changed)  # type: ignore[assignment]
    missing = Property(bool, _g_none, notify=changed)  # type: ignore[assignment]
    engineVar = Property(QObject, _g_var, constant=True)  # type: ignore[assignment]


class VoiceSliders:
    """Speed (-50 … +100 %), pitch (-20 … +20 Hz) and volume (-50 … +50 %)."""

    def __init__(self) -> None:
        self.rate = IntVar(0)
        self.pitch = IntVar(0)
        self.vol = IntVar(0)

    def apply(self, offsets: tuple[int, int, int]) -> None:
        for var, value in zip((self.rate, self.pitch, self.vol), offsets, strict=True):
            var.set(value)

    def voice(self, engine: str, voice_id: str) -> tts_core.Voice:
        return tts_core.voice(engine, voice_id, self.rate.get(), self.pitch.get(), self.vol.get())


class VoicePicker(QObject):
    """The voice (with what it sounds like) and a style preset, which puts its
    rate, pitch and volume on the sliders."""

    page_part = True
    changed = Signal()

    def __init__(self, sliders: VoiceSliders) -> None:
        super().__init__()
        self._sliders = sliders
        self.name = StringVar(VOICE_NAMES[0])
        self.preset = StringVar(STYLE_PRESETS.label("Normal"))
        self.name.trace_add("write", lambda *_: self.changed.emit())
        self.preset.trace_add("write", lambda *_: self._preset_picked())

    def _preset_picked(self) -> None:
        preset = STYLE_PRESETS.get(self.preset.get(), {})
        if preset:
            self._sliders.apply(tts_core.preset_offsets(preset))

    def voice_id(self) -> str:
        return VOICE_IDS.get(self.name.get(), "en-US-BrianMultilingualNeural")

    def short_name(self) -> str:
        """The voice's name without what it sounds like ("Brian")."""
        return self.name.get().split("(")[0].strip()

    def _g_desc(self) -> str:
        return VOICE_DESCS.get(self.name.get(), "")

    def _g_names(self) -> list[str]:
        return list(VOICE_NAMES)

    def _g_presets(self) -> list[str]:
        return list(STYLE_PRESETS.keys())

    def _g_note(self) -> str:
        return tidy(t("tts.ℹ_rate_and_pitch_only_apply_with_edge_tts"))  # (not a QML key: the ℹ)

    def _g_vars(self) -> dict[str, QObject]:
        s = self._sliders
        return {
            "name": self.name,
            "preset": self.preset,
            "rate": s.rate,
            "pitch": s.pitch,
            "vol": s.vol,
        }

    description = Property(str, _g_desc, notify=changed)  # type: ignore[assignment]
    names = Property("QVariantList", _g_names, constant=True)  # type: ignore[assignment]
    presets = Property("QVariantList", _g_presets, constant=True)  # type: ignore[assignment]
    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    pitchNote = Property(str, _g_note, constant=True)  # type: ignore[assignment]
