"""gui/registry.py - which page each tool opens: its Python class and its QML.

A tool's module is imported the first time its page is opened (start-up stays
quick, and one broken tool can't stop the app: the window shows an error page
for it instead)."""

from __future__ import annotations

import importlib
import os
from dataclasses import dataclass
from typing import Any

from core.tools import ToolId

QML = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pages")


@dataclass(frozen=True)
class PageSpec:
    module: str  # gui.pages.<section>.<tool>
    cls: str  # its Page class
    qml: str  # its QML, under gui/pages

    def load(self) -> type[Any]:
        return getattr(importlib.import_module(self.module), self.cls)

    @property
    def qml_path(self) -> str:
        return os.path.join(QML, self.qml)


def _p(module: str, cls: str, qml: str) -> PageSpec:
    return PageSpec("gui.pages." + module, cls, qml)


PAGES: dict[ToolId, PageSpec] = {
    ToolId.AUDIO_REPLACER: _p("audio.replacer", "AudioReplacerPage", "audio/Replacer.qml"),
    ToolId.SILENCE_REMOVER: _p("audio.silence", "SilencePage", "audio/Silence.qml"),
    ToolId.AUDIO_EXTRACTOR: _p("audio.extractor", "AudioExtractorPage", "audio/Extractor.qml"),
    ToolId.LOUDNESS_NORMALIZER: _p("audio.loudness", "LoudnessPage", "audio/Loudness.qml"),
    ToolId.AUDIO_SYNC_SHIFTER: _p("audio.sync", "AudioSyncPage", "audio/Sync.qml"),
    ToolId.MUTER: _p("audio.muter", "MuterPage", "audio/Muter.qml"),
    ToolId.VOICE_CHANGER: _p("audio.voice_changer", "VoiceChangerPage", "audio/VoiceChanger.qml"),
    ToolId.AUDIO_DYNAMICS: _p("audio.dynamics", "AudioDynamicsPage", "audio/Dynamics.qml"),
    ToolId.AUDIO_MIXER: _p("audio.mixer.page", "AudioMixerPage", "audio/Mixer.qml"),
    ToolId.VOICE_ISOLATION: _p(
        "audio.voice_isolation", "VoiceIsolationPage", "audio/VoiceIsolation.qml"
    ),
    ToolId.MUSIC_DUCKER: _p("audio.ducker", "MusicDuckerPage", "audio/Ducker.qml"),
    ToolId.KARAOKE_GENERATOR: _p("audio.karaoke", "KaraokePage", "audio/Karaoke.qml"),
    ToolId.MIDIFIER: _p("audio.midifier", "MidifierPage", "audio/Midifier.qml"),
    ToolId.AUDIO_CONVERTER: _p("audio.exporter.page", "AudioExporterPage", "audio/Exporter.qml"),
    ToolId.LAUGH_TRACK_REMOVER: _p(
        "audio.laugh_track.page", "LaughTrackPage", "audio/LaughTrack.qml"
    ),
    ToolId.TTS_VOICE_OVER: _p("audio.tts.page", "TTSPage", "audio/Tts.qml"),
    ToolId.WAVEFORM_EDITOR: _p("audio.waveform.page", "WaveformPage", "audio/Waveform.qml"),
    ToolId.SHARPEN: _p("visuals.sharpen", "SharpenPage", "visuals/Sharpen.qml"),
}


def spec_of(tool: ToolId) -> PageSpec | None:
    return PAGES.get(tool)
