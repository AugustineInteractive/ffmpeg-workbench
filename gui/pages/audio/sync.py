"""gui/pages/audio/sync.py - Audio Sync Shifter

Fix lip-sync: move the sound later (positive) or earlier (negative) relative to
the picture.

* Lossless (default): the audio track is re-timed with -itsoffset and everything
  is stream-copied - instant, no quality loss, other tracks kept.
* Re-encode: the audio is delayed or trimmed in a filter, for players that
  ignore container timing.
* Drift: sound that slides further out of sync as the video goes on is sped up
  or slowed down very slightly, pitch kept, so it ends in sync too.
"""

from __future__ import annotations

from PySide6.QtCore import Property, Slot

from core import ffmpeg as ff
from core.i18n import t
from core.ops import sync as sy
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.note import ChoiceList
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, StringVar

NUDGES = (-0.5, -0.1, -0.04, 0.04, 0.1, 0.5)


class AudioSyncPage(Page):
    TOOL = ToolId.AUDIO_SYNC_SHIFTER

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.offset_var = StringVar("0.000")
        self.track_var = StringVar()
        self.tracks = ChoiceList()
        self.lossless_var = BooleanVar(True)
        self.drift_var = StringVar("0")
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "synced"))
        self.main_action = self._render

    def _g_nudges(self) -> list[dict[str, object]]:
        return [{"text": f"{d:+g}s", "value": d} for d in NUDGES]

    nudges = Property("QVariantList", _g_nudges, constant=True)  # type: ignore[assignment]

    @Slot(float)
    def nudge(self, d: float) -> None:
        try:
            v = float(self.offset_var.get() or 0)
        except ValueError:
            v = 0.0
        self.offset_var.set(f"{v + d:.3f}")

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        tracks = (
            [
                f"Track {i + 1}: {a.codec}" + (f" [{a.language}]" if a.language else "")
                for i, a in enumerate(self._info.audio_streams)
            ]
            if self._info
            else []
        )
        self.tracks.set(tracks or ["(no audio)"])
        self.track_var.set(tracks[0] if tracks else "(no audio)")
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "synced"))

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        if not info.has_audio:
            dialogs.showwarning(t("common.warning"), t("sync.this_video_has_no_audio"))
            return
        try:
            offset = float(self.offset_var.get().replace(",", "."))
            drift = float(self.drift_var.get().replace(",", ".") or 0)
        except ValueError:
            dialogs.showwarning(t("common.warning"), t("sync.the_shift_must_be_a_number_of"))
            return
        out = common.output_for(self, self.out_row, src, "synced")
        if not out:
            return
        track = max(0, self.tracks.index(self.track_var.get()))
        if self.lossless_var.get() and not drift:
            cmd = sy.lossless_cmd(src, out, offset, track, len(info.audio_streams))
        else:
            try:
                cmd = sy.reencode_cmd(src, out, offset, track, info.duration, drift)
            except ValueError as exc:
                dialogs.showwarning(t("common.warning"), str(exc))
                return
        self.log_line(t("sync.shifting_audio_by_offset_3f_s", offset=offset))
        if drift:
            self.log_line(t("sync.fixing_drift", drift=f"{drift:+.3f}"))
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=info.duration or None,
            output=out,
            inputs=[src],
            name="Audio Sync",
        )
