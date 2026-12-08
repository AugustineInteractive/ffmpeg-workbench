"""gui/pages/audio/mixer/track.py - one track of the Audio Mixer: its file, type,
volume, pan, start, fades, loop and mute (the QML binds to ``track.vars``)."""

from __future__ import annotations

import os
from collections.abc import Sequence
from enum import StrEnum
from typing import Any

from PySide6.QtCore import Property, QObject, Slot

from core.drop_route import from_uri
from core.i18n import Labels, t
from gui.bridge import tidy
from gui.kit import dialogs
from gui.kit.var import BooleanVar, DoubleVar, StringVar

MAX_TRACKS = 8

TRACK_TYPES = [
    t("mixer.narration_voice"),
    t("mixer.background_music"),
    t("mixer.sound_effect"),
    t("mixer.instrumental"),
    t("mixer.ambient_room_tone"),
    t("mixer.original_video_audio"),
    t("mixer.interview"),
    t("mixer.other"),
]
#: the track types that dip under the voices when the music is ducked
DUCKING_TYPES = frozenset({TRACK_TYPES[1], TRACK_TYPES[3], TRACK_TYPES[4]})


class MixOutput(StrEnum):
    AAC_256 = "aac256"
    AAC_320 = "aac320"
    MP3 = "mp3"
    WAV = "wav"
    FLAC = "flac"


MIX_OUTPUTS = Labels(
    "mixer.mix_outputs",
    {
        MixOutput.AAC_256: "AAC 256k  (keep video)",
        MixOutput.AAC_320: "AAC 320k  (keep video)",
        MixOutput.MP3: "MP3 320k  (audio only)",
        MixOutput.WAV: "WAV  (audio only)",
        MixOutput.FLAC: "FLAC  (audio only)",
    },
)
#: the outputs without the video -> their file extension
AUDIO_ONLY = {MixOutput.MP3: ".mp3", MixOutput.WAV: ".wav", MixOutput.FLAC: ".flac"}


def type_choices() -> list[dict[str, str]]:
    """The track types for a drop-down: the setting keeps 1.4's text, shown tidied."""
    return [{"value": v, "text": tidy(v)} for v in TRACK_TYPES]


class Track(QObject):
    def __init__(self, idx: int) -> None:
        super().__init__()
        self.idx = idx
        self.path = ""
        self.path_var = StringVar()
        self.type_var = StringVar(TRACK_TYPES[idx % len(TRACK_TYPES)])
        self.vol_var = DoubleVar(1.0)
        self.pan_var = DoubleVar(0.0)  # -1 = full left, +1 = full right
        self.offset_var = StringVar("0")  # seconds into video
        self.fadein_var = StringVar("0")
        self.fadeout_var = StringVar("0")
        self.mute_var = BooleanVar(False)
        self.full_path = ""
        self.loop_var = BooleanVar(False)
        self.enabled = BooleanVar(True)

    def _g_vars(self) -> dict[str, QObject]:
        return {
            "path": self.path_var,
            "type": self.type_var,
            "volume": self.vol_var,
            "pan": self.pan_var,
            "offset": self.offset_var,
            "fadeIn": self.fadein_var,
            "fadeOut": self.fadeout_var,
            "mute": self.mute_var,
            "loop": self.loop_var,
            "enabled": self.enabled,
        }

    def _g_number(self) -> int:
        return self.idx + 1

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    number = Property(int, _g_number, constant=True)  # type: ignore[assignment]

    @Slot()
    def browse(self) -> None:
        p = dialogs.ask_open("media", title=t("mixer.audio_video"))
        if p:
            self.path = self.full_path = p
            self.path_var.set(p)

    def drop(self, path: str) -> None:
        self.path = self.full_path = path
        self.path_var.set(path)

    @Slot("QVariantList", result=bool)
    def dropUrls(self, urls: Sequence[Any]) -> bool:
        """Files dropped on the track: the first one that is a file goes in."""
        for url in urls:
            path = url.toLocalFile() if hasattr(url, "toLocalFile") else from_uri(str(url))
            if path and os.path.isfile(path):
                self.drop(path)
                return True
        return False
