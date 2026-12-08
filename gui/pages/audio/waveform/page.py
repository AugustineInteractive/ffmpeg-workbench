"""gui/pages/audio/waveform/page.py - Waveform Editor

See a file's waveform, select parts of it and mute, boost, duck or bleep them
(a tone over a word), and listen to the selection with the changes.  FFmpeg
measures the peak of every slice of the sound in one pass; regions change the
level with 20 ms ramps, so there are no clicks at their edges.  Export the whole
video with the new sound, or the sound alone.
"""

from __future__ import annotations

import math
import os
import shutil
import tempfile
import time
from functools import partial
from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import tasks, ui
from core.i18n import t
from core.ops import waveform as wf
from core.ops.shared import AUDIO_ONLY_EXTS
from core.tools import ToolId
from gui.kit import dialogs, listen
from gui.kit.note import Note
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import StringVar
from gui.pages.audio.waveform.view import WaveView, fmt

PREVIEW_MAX = 60.0  # seconds of the selection played at most


def _label(action: str, db: float) -> str:
    return {
        "mute": "MUTE",
        "boost": f"BOOST +{db:g} dB",
        "duck": f"DUCK -{db:g} dB",
        "bleep": "BLEEP",
    }[action]


class WaveformPage(Page):
    TOOL = ToolId.WAVEFORM_EDITOR
    regionsChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.file_path = ""
        self.duration = 0.0
        self._info: ff.MediaInfo | None = None
        self._regions: list[wf.Region] = []  # (start, end, action, dB)
        self._load_id = 0
        self._play_job = ""
        self.view = WaveView(self._regions, self._sync_marks)
        self._src_var = StringVar()
        self.src_row = FileBox(self._src_var, kind="media", on_change=self._load)
        self.info_note = Note()
        self._in_var = StringVar("0")
        self._out_var_t = StringVar("0")
        self._vol_adj = StringVar("6")
        self._export_mode = StringVar("video")
        self._export_mode.trace_add("write", lambda *_: self._mode_changed())
        self._out_var = StringVar()
        self.out_row = SaveBox(self._out_var, kind="media", suggest=self._suggest)
        self.view.set_message(t_choose())
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_regions(self) -> list[str]:
        return [f"{fmt(s)} → {fmt(e)}   [{_label(a, db)}]" for s, e, a, db in self._regions]

    def _g_selection(self) -> str:
        return f"{self.view.mark_out - self.view.mark_in:.2f}s"

    regionLines = Property("QVariantList", _g_regions, notify=regionsChanged)  # type: ignore[assignment]
    selection = Property(str, _g_selection, notify=regionsChanged)  # type: ignore[assignment]

    def _suggest(self) -> str:
        if not self.file_path:
            return ""
        audio = self._export_mode.get() == "audio" or not (self._info and self._info.has_video)
        return self.suggest_output(self.file_path, "edited", ".wav" if audio else None)

    def _mode_changed(self) -> None:
        if self.file_path:
            self.out_row.set(self._suggest())

    # ── loading ─────────────────────────────────────────────────────────────
    def _load(self, path: str) -> None:
        """New file: forget everything about the previous one, then analyse."""
        self._load_id += 1
        my_id = self._load_id
        self.file_path, self.duration, self._info = path, 0.0, None
        self.view.peaks, self.view.duration = [], 0.0
        self._regions.clear()
        self.view.mark_in = self.view.mark_out = 0.0
        self.view.span = (0.0, 0.0)
        self.info_note.set(t("waveform.reading_the_file"))
        self.view.set_message(t("waveform.reading_the_file"))
        self.regionsChanged.emit()
        tasks.submit(
            partial(self._analyse, path),
            on_done=lambda res: self._loaded(my_id, res),
            on_error=lambda e: self._failed(my_id, e),
            name="Waveform",
        )

    @staticmethod
    def _analyse(path: str) -> tuple[ff.MediaInfo, list[float], float]:
        info = ff.probe(path)
        if not info.has_audio:
            raise ValueError("This file has no audio.")
        rate = info.require_audio().sample_rate or 48000
        dur = info.duration or 0.0
        slices = max(200, min(20000, int(dur * 100)))  # up to 10 ms resolution
        slice_samples = max(64, math.ceil(dur * rate / slices)) if dur else 4800
        tmp = tempfile.mkdtemp(prefix="wme_wave_")
        try:
            out = os.path.join(tmp, "peaks.txt")
            res = ff.run(wf.peaks_cmd(path, slice_samples, out), cwd=tmp)
            if res.returncode != 0 or not os.path.isfile(out):
                raise RuntimeError(
                    "FFmpeg could not read the audio:\n" + "\n".join(res.log_tail[-4:])
                )
            peaks = wf.read_peaks(out)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return info, peaks, slice_samples / rate

    def _loaded(self, my_id: int, res: tuple[ff.MediaInfo, list[float], float]) -> None:
        if my_id != self._load_id:
            return  # a newer file was chosen meanwhile
        info, peaks, slice_s = res
        self._info = info
        self.duration = info.duration or len(peaks) * slice_s
        self.view.peaks, self.view.duration = peaks, self.duration
        self.view.mark_out = self.duration
        self.view.span = (0.0, self.duration)
        a = info.require_audio()
        self.info_note.set(
            t(
                "waveform.duration_codec_sample_rate_hz_value",
                duration=fmt(self.duration),
                codec=a.codec,
                sample_rate=a.sample_rate,
                value=a.channel_layout or str(a.channels) + " ch",
            )
        )
        self.view.set_message("")
        self._sync_marks()
        if not self.out_row.path:
            self.out_row.set(self._suggest())
        self.log_line(
            t(
                "waveform.waveform_ready_peaks_slices_of_slice_s",
                peaks=len(peaks),
                slice_s=slice_s * 1000,
            )
        )

    def _failed(self, my_id: int, exc: BaseException) -> None:
        if my_id != self._load_id:
            return
        self.file_path = ""
        self.info_note.set("")
        self.view.set_message(t_choose())
        self.log_line(f"❌ {exc}")
        dialogs.showwarning(t("common.warning"), str(exc))

    # ── marks ───────────────────────────────────────────────────────────────
    @Slot()
    def typedMarks(self) -> None:
        try:
            a = ff.parse_time(self._in_var.get() or "0")
            b = ff.parse_time(self._out_var_t.get() or "0")
        except ValueError:
            self._sync_marks()
            return
        a, b = max(0.0, min(a, self.duration)), max(0.0, min(b, self.duration))
        self.view.mark_in, self.view.mark_out = min(a, b), max(a, b)
        self._sync_marks()

    def _sync_marks(self) -> None:
        self._in_var.set(fmt(self.view.mark_in))
        self._out_var_t.set(fmt(self.view.mark_out))
        self.regionsChanged.emit()
        self.view.redraw()

    def mark_in(self) -> None:
        """i: In where the selection being heard is (or stays)."""
        if self.view.playhead >= 0:
            self.view.mark_in = min(self.view.playhead, self.view.mark_out)
            self._sync_marks()

    def mark_out(self) -> None:
        if self.view.playhead >= 0:
            self.view.mark_out = max(self.view.playhead, self.view.mark_in)
            self._sync_marks()

    # ── regions ─────────────────────────────────────────────────────────────
    @Slot(str)
    def addRegion(self, action: str) -> None:
        s, e = self.view.mark_in, self.view.mark_out
        if e - s < 0.01:
            dialogs.showwarning(
                t("waveform.no_selection_title"), t("waveform.no_selection_message")
            )
            return
        db = 0.0
        if action in ("boost", "duck"):
            try:
                db = abs(float(self._vol_adj.get().replace("dB", "")))
            except ValueError:
                db = -1
            if not 0 < db <= 30:
                dialogs.showwarning(
                    t("common.warning"), t("waveform.the_amount_must_be_between_0_1")
                )
                return
        self._regions.append((s, e, action, db))
        self.regionsChanged.emit()
        self.view.redraw()
        self.log_line(
            t("waveform.region_added_label_at_s_e", label=_label(action, db), s=fmt(s), e=fmt(e))
        )

    @Slot(int)
    def removeRegion(self, index: int) -> None:
        if 0 <= index < len(self._regions):
            self._regions.pop(index)
            self.regionsChanged.emit()
            self.view.redraw()

    @Slot()
    def clearRegions(self) -> None:
        self._regions.clear()
        self.regionsChanged.emit()
        self.view.redraw()

    # ── listening ───────────────────────────────────────────────────────────
    @Slot()
    def playSelection(self) -> None:
        """Hear the selection (all of it when nothing is selected) with the regions applied."""
        if not self.file_path or self.duration <= 0:
            dialogs.showwarning(t("waveform.no_file_title"), t("common.no_input"))
            return
        s, e = self.view.mark_in, self.view.mark_out
        if e - s < 0.05:
            s, e = 0.0, self.duration
        e = min(e, s + PREVIEW_MAX)
        self.stop_preview()
        af = wf.preview_filter(self._regions, s, e)
        listen.preview_audio(
            self.file_path, af, start=s, seconds=e - s, on_started=partial(self._playing, s, e)
        )

    def _playing(self, start: float, end: float, player: Any) -> None:
        """The selection is being heard: the playhead follows it."""
        self.preview_proc = player
        began = time.monotonic()

        def tick() -> None:
            at = start + time.monotonic() - began
            alive = self.preview_proc is player and player.poll() is None
            if not alive or at > end:
                self.view.playhead = -1.0
                self._play_job = ""
            else:
                self.view.playhead = at
                self._play_job = ui.after(40, tick)
            self.view.redraw()

        if self._play_job:
            ui.after_cancel(self._play_job)
        tick()

    def stop_preview(self) -> None:
        super().stop_preview()
        if self.view.playhead >= 0:
            self.view.playhead = -1.0
            self.view.redraw()

    # ── export ──────────────────────────────────────────────────────────────
    def _render(self) -> None:
        src, info = self.file_path, self._info
        if not src or info is None:
            dialogs.showwarning(t("waveform.no_file_title"), t("common.no_input"))
            return
        if not self._regions:
            dialogs.showwarning(t("waveform.no_regions_title"), t("waveform.no_regions_message"))
            return
        audio_only = self._export_mode.get() == "audio" or not info.has_video
        out = self.out_row.path or self._suggest()
        if audio_only and not out.lower().endswith(AUDIO_ONLY_EXTS):
            out = os.path.splitext(out)[0] + ".wav"
        out = self.confirm_output(out, [src], default_ext=".wav" if audio_only else ".mp4")
        if not out:
            return
        self.out_row.set(out)
        cmd = wf.apply_cmd(src, out, self._regions, audio_only=audio_only)
        self.log_line(t("waveform.applying_regions_region_s", regions=len(self._regions)))
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=self.duration or None,
            output=out,
            inputs=[src],
            name="Waveform Editor",
        )


def t_choose() -> str:
    return t("waveform.choose_a_file")
