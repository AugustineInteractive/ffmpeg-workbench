"""gui/pages/audio/mixer/page.py - Audio Mixer

Mix up to 8 audio tracks (narration, music, sound effects...) over a video, each
with its own volume, pan, fade in and out, and start time - Fairlight's use for
creators: a voice-over on a video, music under it at a lower level, effects at
moments, sounds panned left or right.  "Duck the music": music, instrumental and
ambience tracks dip by themselves whenever a voice (narration, an interview, the
video's own sound) is heard.  The video is kept, with the new mixed sound.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from typing import Any, ClassVar

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import filekinds
from core.i18n import t
from core.ops import mixer as mx
from core.ops.shared import AUDIO_ONLY_EXTS
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.kit.widgets import ChoiceBox
from gui.pages.audio.mixer.track import (
    AUDIO_ONLY,
    DUCKING_TYPES,
    MAX_TRACKS,
    MIX_OUTPUTS,
    MixOutput,
    Track,
    type_choices,
)


class AudioMixerPage(Page):
    TOOL = ToolId.AUDIO_MIXER
    #: the video and output boxes hold what 1.4 saved as vid_var / out_var
    RECIPE_KEYS: ClassVar[dict[str, str]] = {"vid_row.var": "vid_var", "out_row.var": "out_var"}
    tracksChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.video_path = ""
        self.tracks: list[Track] = []
        self.vid_var = StringVar()
        self.vid_row = FileBox(self.vid_var, on_change=self._set_video)
        self.keep_vid_audio_var = BooleanVar(False)
        self.vid_audio_vol_var = DoubleVar(0.5)
        self.master_vol_var = DoubleVar(1.0)
        self.normalize_var = BooleanVar(True)
        self.out_fmt = ChoiceBox(MIX_OUTPUTS, MixOutput.AAC_256)
        self.duck_var = BooleanVar(False)
        self.out_var = StringVar()
        self.out_row = SaveBox(self.out_var, kind="media", ext=".mp4")
        for _ in range(3):
            self._add_track()
        self.main_action = self._render

    def _out_ext(self) -> str:
        return AUDIO_ONLY.get(self.out_fmt.value, ".mp4")

    # what the QML shows ────────────────────────────────────────────────────
    def _g_tracks(self) -> Sequence[Track]:
        return list(self.tracks)

    def _g_count(self) -> str:
        return t("mixer.tracks_tracks", tracks=len(self.tracks))

    def _g_types(self) -> list[dict[str, str]]:
        return type_choices()

    trackList = Property("QVariantList", _g_tracks, notify=tracksChanged)  # type: ignore[assignment]
    countText = Property(str, _g_count, notify=tracksChanged)  # type: ignore[assignment]
    typeChoices = Property("QVariantList", _g_types, constant=True)  # type: ignore[assignment]

    # ── tracks ──────────────────────────────────────────────────────────────
    @Slot()
    def addTrack(self) -> None:
        self._add_track()

    def _add_track(self) -> None:
        if len(self.tracks) >= MAX_TRACKS:
            dialogs.showinfo(
                t("mixer.max_tracks"),
                t("mixer.maximum_max_tracks_tracks_supported", max_tracks=MAX_TRACKS),
            )
            return
        self.tracks.append(Track(len(self.tracks)))
        self.tracksChanged.emit()

    @Slot()
    def removeLastTrack(self) -> None:
        if self.tracks:
            self.tracks.pop()
            self.tracksChanged.emit()

    def load_file(self, path: str) -> bool:
        """A dropped file: an audio file becomes a new track, anything else the video."""
        if filekinds.kind_of(path) == "audio":
            if len(self.tracks) >= MAX_TRACKS:
                return False
            self._add_track()
            self.tracks[-1].drop(path)
            return True
        self.vid_var.set(path)
        self._set_video(path)
        return True

    def _set_video(self, p: str) -> None:
        if p:
            self.video_path = p
            self.out_var.set(os.path.splitext(p)[0] + "_mixed.mp4")

    # ── render ──────────────────────────────────────────────────────────────
    def _track_spec(self, trk: Track, path: str) -> mx.Track | None:
        tinfo = ff.try_probe(path)
        if tinfo is None or not tinfo.has_audio:
            dialogs.showwarning(
                t("common.warning"),
                t("mixer.track_idx_has_no_readable_audio_path", idx=trk.idx + 1, path=path),
            )
            return None
        try:
            offset = ff.parse_time(trk.offset_var.get() or "0")
            fade_in = float(trk.fadein_var.get() or 0)
            fade_out = float(trk.fadeout_var.get() or 0)
        except ValueError:
            dialogs.showwarning(
                t("common.warning"), t("mixer.track_idx_start_and_fades_must_be", idx=trk.idx + 1)
            )
            return None
        return mx.Track(
            path,
            tinfo.duration,
            offset,
            fade_in,
            fade_out,
            float(trk.vol_var.get()),
            float(trk.pan_var.get()),
            trk.loop_var.get(),
            duck=trk.type_var.get() in DUCKING_TYPES,
        )

    def _track_specs(
        self, active: list[Any], path_of: Callable[[Any], str]
    ) -> list[mx.Track] | None:
        """Every active track as a spec; None (after saying why) when one can't be used."""
        specs: list[mx.Track] = []
        for trk in active:
            spec = self._track_spec(trk, path_of(trk))
            if spec is None:
                return None
            specs.append(spec)
        return specs

    @staticmethod
    def _track_path(trk: Track) -> str:
        typed = trk.path_var.get().strip()
        return typed if os.path.isfile(typed) else trk.full_path or trk.path

    def _render(self) -> None:
        video = (self.vid_var.get() or self.video_path).strip()
        info = common.check_source(self, video)
        if info is None:
            return
        active = [
            trk
            for trk in self.tracks
            if trk.enabled.get() and not trk.mute_var.get() and self._track_path(trk)
        ]
        if not active and not self.keep_vid_audio_var.get():
            dialogs.showwarning(t("mixer.no_tracks_title"), t("mixer.no_tracks_message"))
            return
        tracks = self._track_specs(active, self._track_path)
        if tracks is None:
            return
        keep_own = self.keep_vid_audio_var.get() and info.has_audio
        if not tracks and not keep_own:
            dialogs.showwarning(t("mixer.no_tracks_title"), t("mixer.no_tracks_message"))
            return
        self._mix(video, info, tracks, [self._track_path(x) for x in active], keep_own)

    def _mix(
        self,
        video: str,
        info: ff.MediaInfo,
        tracks: list[mx.Track],
        paths: list[str],
        keep_own: bool,
    ) -> None:
        master = mx.Master(
            video_volume=float(self.vid_audio_vol_var.get()) if keep_own else None,
            volume=float(self.master_vol_var.get()),
            normalise=self.normalize_var.get(),
            duck=self.duck_var.get(),
        )
        sources = len(tracks) + (1 if keep_own else 0)
        fmt = self.out_fmt.value
        audio_only = fmt in AUDIO_ONLY
        out = self.out_var.get().strip() or self.suggest_output(video, "mixed", ".mp4")
        if audio_only and not out.lower().endswith(AUDIO_ONLY_EXTS):
            out = os.path.splitext(out)[0] + AUDIO_ONLY[fmt]
        out = self.confirm_output(out, [video, *paths])
        if not out:
            return
        self.out_var.set(out)
        bitrate = "320k" if fmt is MixOutput.AAC_320 else "256k"
        cmd = mx.mix_cmd(
            video, tracks, master, info.duration, out, audio_only=audio_only, bitrate=bitrate
        )
        self.log_line(
            t("mixer.mixing_sources_source_s_out", sources=sources, out=os.path.basename(out))
        )
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=info.duration,
            output=out,
            inputs=[video, *paths],
            name="Audio Mixer",
        )
