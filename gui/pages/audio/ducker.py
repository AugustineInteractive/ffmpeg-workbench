"""gui/pages/audio/ducker.py - Music Ducker

Lowers background music by itself whenever speech is heard in the video's own
sound (FFmpeg's sidechain compressor): the classic voice-commentary-over-music
workflow.  The music can start later, fade in and out, and loop to the video's
length.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Property, QObject, Slot

from core import ffmpeg as ff
from core import filekinds
from core.i18n import t
from core.ops import duck as dk
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.time_fields import Moment
from gui.kit.var import BooleanVar, DoubleVar, StringVar

PRESETS = {
    t("ducker.gentle_podcast"): dict(threshold=0.025, ratio=4, attack=20, release=600),
    t("ducker.standard_youtube"): dict(threshold=0.015, ratio=8, attack=10, release=300),
    t("ducker.aggressive_speech"): dict(threshold=0.010, ratio=15, attack=5, release=200),
    t("ducker.full_mute_on_voice"): dict(threshold=0.010, ratio=20, attack=5, release=150),
}


class MusicTiming(QObject):
    """Where in the video the music starts, and how long it fades in and out."""

    page_part = True

    def __init__(self) -> None:
        super().__init__()
        self.start = Moment("0")
        self.fade_in = StringVar("0")
        self.fade_out = StringVar("0")

    def _g_start(self) -> QObject:
        return self.start

    def _g_in(self) -> QObject:
        return self.fade_in

    def _g_out(self) -> QObject:
        return self.fade_out

    startAt = Property(QObject, _g_start, constant=True)  # type: ignore[assignment]
    fadeIn = Property(QObject, _g_in, constant=True)  # type: ignore[assignment]
    fadeOut = Property(QObject, _g_out, constant=True)  # type: ignore[assignment]

    def values(self) -> tuple[float, float, float]:
        """(start, fade in, fade out) in seconds.  ValueError with a sentence."""
        start = self.start.seconds(0.0, t("ducker.music_starts_at")) or 0.0
        fade_in = common.number(self.fade_in.get() or "0", t("ducker.fade_in"), 0, 600)
        fade_out = common.number(self.fade_out.get() or "0", t("ducker.fade_out"), 0, 600)
        return start, fade_in, fade_out


class MusicDuckerPage(Page):
    TOOL = ToolId.MUSIC_DUCKER

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._src_var = StringVar()
        self.src_row = FileBox(self._src_var, on_change=self._source_chosen)
        self._music_var = StringVar()
        self.music_row = FileBox(self._music_var, kind="media", drops="audio")
        self._preset_var = StringVar(t("ducker.standard_youtube"))
        self._preset_var.trace_add("write", lambda *_: self._apply_preset())
        self._music_vol = DoubleVar(0.8)
        self._threshold = DoubleVar(0.015)
        self._ratio = DoubleVar(8.0)
        self._attack = StringVar("10")
        self._release = StringVar("300")
        self._loop_music = BooleanVar(True)
        self._normalize = BooleanVar(True)
        self.timing = MusicTiming()
        self._out_var = StringVar()
        self.out_row = SaveBox(
            self._out_var, suggest=lambda: self.suggest_output(self.src_row.path, "ducked")
        )
        self.main_action = self._render

    def _g_presets(self) -> list[str]:
        return list(PRESETS)

    presetChoices = Property("QVariantList", _g_presets, constant=True)  # type: ignore[assignment]

    @Slot()
    def applyPreset(self) -> None:
        self._apply_preset()

    def _apply_preset(self) -> None:
        p = PRESETS.get(self._preset_var.get())
        if p:
            self._threshold.set(p["threshold"])
            self._ratio.set(p["ratio"])
            self._attack.set(str(p["attack"]))
            self._release.set(str(p["release"]))

    def _source_chosen(self, path: str) -> None:
        if not self._out_var.get():
            self._out_var.set(os.path.splitext(path)[0] + "_ducked.mp4")

    def load_file(self, path: str) -> bool:
        """A dropped file: sound becomes the music once there is a video, anything
        else the video (with speech) to duck under."""
        src = self._src_var.get().strip()
        if filekinds.kind_of(path) == "audio" and src and os.path.isfile(src):
            self._music_var.set(path)
            return True
        self._src_var.set(path)
        self._source_chosen(path)
        return True

    def _render(self) -> None:
        src = self._src_var.get().strip()
        music = self._music_var.get().strip()
        out = self._out_var.get().strip()
        if not src or not os.path.exists(src):
            dialogs.showwarning(t("common.warning"), t("ducker.msg_no_source"))
            return
        if not music or not os.path.exists(music):
            dialogs.showwarning(t("common.warning"), t("ducker.msg_no_music"))
            return
        info = ff.try_probe(src)
        if info is None or not info.has_audio:
            dialogs.showwarning(
                t("common.warning"), t("ducker.the_video_needs_a_voice_speech_audio")
            )
            return
        out = self.confirm_output(out or self.suggest_output(src, "ducked"), [src, music])
        if not out:
            return
        self._out_var.set(out)
        duck = self._ducking()
        if duck is None:
            return
        cmd = dk.duck_cmd(src, music, out, info.duration, duck)
        self.log_line(t("ducker.ducking_music_into_src", src=os.path.basename(src)))
        self.log_line(
            t(
                "ducker.threshold_threshold_ratio_ratio_1_attack_attack",
                threshold=duck.threshold,
                ratio=int(duck.ratio),
                attack=int(duck.attack),
                release=int(duck.release),
                music_vol=float(self._music_vol.get()),
            )
        )
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=info.duration,
            output=out,
            inputs=[src, music],
            name="Music Ducker",
        )

    def _ducking(self) -> dk.Ducking | None:
        """The settings as typed; None after saying what's wrong."""
        try:
            threshold = float(self._threshold.get())
            ratio = float(self._ratio.get())
            attack = float(self._attack.get())
            release = float(self._release.get())
            music_vol = float(self._music_vol.get())
        except ValueError:
            dialogs.showwarning(t("common.warning"), t("ducker.msg_invalid_values"))
            return None
        try:
            music_start, fade_in, fade_out = self.timing.values()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return None
        return dk.Ducking(
            threshold=threshold,
            ratio=ratio,
            attack=attack,
            release=release,
            music_volume=music_vol,
            loop_music=self._loop_music.get(),
            normalise=self._normalize.get(),
            music_start=music_start,
            fade_in=fade_in,
            fade_out=fade_out,
        ).clamped()
