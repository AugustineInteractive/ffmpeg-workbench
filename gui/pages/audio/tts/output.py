"""TTS Voice-Over: where the speech goes - saved alone in a chosen format, or put
on a video (where; mixed with, replacing or ducking its sound) - and the extras."""

from __future__ import annotations

import os
from typing import cast

from PySide6.QtCore import Property, QObject

from core.i18n import t, t_or
from core.ops import voiceover as vo
from gui.kit.time_fields import Moment
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.kit.widgets import ChoiceBox
from gui.pages.audio.tts.shared import SPEECH_FORMATS


class OutputMode:
    """Alone or on a video, the speech's format, and the file to save."""

    def __init__(self) -> None:
        self.mode = StringVar("standalone")
        self.fmt = ChoiceBox(SPEECH_FORMATS, vo.SpeechFormat.MP3_320)
        self.out = StringVar()

    def on_video(self) -> bool:
        return self.mode.get() == "video"

    def ext(self) -> str:
        """A video, or the speech alone in the chosen format."""
        return ".mp4" if self.on_video() else vo.SPEECH_EXT[self.fmt.value]


class VideoBox:
    """The video the speech goes on: the file, when the speech starts, mixed with,
    replacing or ducking its sound (and how loud the original stays), and how the
    video is written."""

    def __init__(self) -> None:
        self.path = StringVar()
        self.timestamp = Moment("0")
        self.mix_mode = StringVar("mix")
        self.orig_vol = DoubleVar(0.5)
        outs = {
            vo.VideoOut.COPY: t_or(
                "tts.copy_video_stream", "Copy video stream  (fast, no re-encode)"
            ),
            vo.VideoOut.CRF18: t("tts.re_encode_h_264_crf_18_high_quality"),
            vo.VideoOut.CRF23: t("tts.re_encode_h_264_crf_23_balanced"),
        }
        self.fmt = ChoiceBox(outs, vo.VideoOut.COPY)

    def keeps_original(self) -> bool:
        """The video's own sound is heard (mixed, or ducked under the voice)."""
        return self.mix_mode.get() != "replace"


class Extras:
    """Subtitles alongside, loudness levelling and silence before and after."""

    def __init__(self) -> None:
        self.srt = BooleanVar(False)
        self.normalise = BooleanVar(True)
        self.pad_before = StringVar("0.0")
        self.pad_after = StringVar("0.3")

    def pads(self) -> tuple[float, float]:
        """Silence before and after (ValueError when one isn't a number)."""
        return (
            max(0.0, float(self.pad_before.get() or 0)),
            max(0.0, float(self.pad_after.get() or 0)),
        )


class Destination(QObject):
    """The three boxes' settings for the QML, by a short name."""

    page_part = True

    def __init__(self, output: OutputMode, video: VideoBox, extras: Extras) -> None:
        super().__init__()
        self._o, self._v, self._x = output, video, extras

    def _g_vars(self) -> dict[str, QObject]:
        o, v, x = self._o, self._v, self._x
        return {
            "mode": o.mode, "format": cast("QObject", o.fmt.text), "mixMode": v.mix_mode, "origVol": v.orig_vol,
            "videoOut": cast("QObject", v.fmt.text), "srt": x.srt, "normalise": x.normalise,
            "padBefore": x.pad_before, "padAfter": x.pad_after,
        }  # fmt: skip

    def _g_lists(self) -> dict[str, list[str]]:
        return {
            "formats": cast("list[str]", self._o.fmt.labels),
            "videoOuts": cast("list[str]", self._v.fmt.labels),
        }

    def _g_moment(self) -> QObject:
        return self._v.timestamp

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    lists = Property("QVariantMap", _g_lists, constant=True)  # type: ignore[assignment]
    insertAt = Property(QObject, _g_moment, constant=True)  # type: ignore[assignment]


def default_speech_path(fmt: vo.SpeechFormat) -> str:
    """Where speech saved alone goes when no file is named."""
    return os.path.join(os.path.expanduser("~"), "voiceover" + vo.SPEECH_EXT[fmt])
