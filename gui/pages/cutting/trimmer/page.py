"""Quick Trimmer: the page - the source, the timeline and its marks (typed, to the
frame, or dragged), the preview, the export options and the export itself
(export.py builds the commands)."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import ClassVar

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core.i18n import t
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.time_fields import Moment, fps_of
from gui.kit.timeline import TimeRange, snap
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.pages.cutting.trimmer import export
from gui.pages.cutting.trimmer.keyframes import Keyframes

#: the shortest part that can be kept (a frame or so)
MIN_PART = 0.04


def parse_time(time_str: str) -> float:
    """HH:MM:SS.ms, MM:SS.ms, seconds (',' accepted as decimal point).
    Raises ValueError on anything else - never silently returns 0."""
    return ff.parse_time(time_str)


def fmt_time(seconds: float) -> str:
    """Seconds -> MM:SS.mmm (or HH:MM:SS.mmm)."""
    return ff.format_time(seconds)


class TrimmerPage(Page):
    TOOL = ToolId.QUICK_TRIMMER
    #: the marks live in their fields; recipes have always saved them by these names
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "start_mark.var": "_start_var",
        "end_mark.var": "_end_var",
    }
    accepted_kinds: ClassVar[tuple[str, ...]] = ("video",)

    keyframesChanged = Signal()
    lengthChanged = Signal()
    #: the QML plays start..end in the page's preview (Space, the button)
    selectionPlay = Signal(float, float)

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.file_path = ""
        self.duration = 0.0
        self._last: tuple[float, float] | None = None  # the last good (start, end)
        self._syncing = False
        self._src_var = StringVar()
        self.src_row = FileBox(self._src_var, kind="video", on_change=self._source_chosen)
        self.preview = Preview()
        self.preview.frameShown.connect(self._frame_shown)
        self.timeline = TimeRange(on_change=self._dragged)
        self.start_mark = self._mark("start", t("time_fields.from_the_frame_shown"))
        self.end_mark = self._mark("end", t("time_fields.to_the_frame_shown"))
        self._scrub = DoubleVar(0.0)
        self._copy_mode = BooleanVar(True)
        self._crf_var = StringVar("18")
        self._cut_out = BooleanVar(False)
        self._fade_var = StringVar("0")
        self._out_var = StringVar()
        self.out_row = SaveBox(self._out_var, suggest=self._suggested_out)
        self.keyframes = Keyframes(found=self.keyframesChanged.emit)
        self._copy_mode.trace_add("write", lambda *_: self.keyframesChanged.emit())
        self._cut_out.trace_add("write", lambda *_: self.mode_changed())
        self.main_action = self._run_trim

    def _mark(self, which: str, tip: str) -> Moment:
        def typing() -> None:
            self._typing(which)

        return Moment("00:00.00", source=self._source, on_change=typing, tip=tip, fmt=fmt_time)

    def _source(self) -> str | None:
        return self.file_path or None

    @property
    def _start_var(self) -> StringVar:
        return self.start_mark.var

    @property
    def _end_var(self) -> StringVar:
        return self.end_mark.var

    # ── what the window asks (tabs/kit/contracts.py) ─────────────────────────
    def transport(self) -> TimeRange:
        return self.timeline

    def mark_in(self) -> None:
        self._mark_here("start")

    def mark_out(self) -> None:
        self._mark_here("end")

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        return {"preview_selection": self._preview_selection, "cut_mode": self.flip_cut_out}

    def on_hide(self) -> None:
        super().on_hide()
        self.preview.stop()

    # ── what the QML shows ──────────────────────────────────────────────────
    def _g_keyframes(self) -> list[float]:
        return list(self.keyframes.times) if self._copy_mode.get() else []

    def _g_length(self) -> str:
        start, end = self.span()
        return t("trimmer.clip_length_sel", sel=fmt_time(max(0.0, end - start)))

    keyframeTimes = Property("QVariantList", _g_keyframes, notify=keyframesChanged)  # type: ignore[assignment]
    lengthText = Property(str, _g_length, notify=lengthChanged)  # type: ignore[assignment]

    @Slot(str)
    def applyTyped(self, which: str) -> None:
        self._apply_typed_times(which)

    @Slot(str, int)
    def nudge(self, which: str, frames: int) -> None:
        """Move a mark *frames* frames (on the video's frame grid)."""
        if not self.file_path:
            return
        moment = self.start_mark if which == "start" else self.end_mark
        default = 0.0 if which == "start" else self.duration
        at = snap(self._seconds(moment, default), self.timeline.fps, frames)
        moment.var.set(fmt_time(at))
        self._apply_typed_times(which)

    @Slot(str)
    def markHere(self, which: str) -> None:
        self._mark_here(which)

    @Slot()
    def snapStart(self) -> None:
        self._snap_start()

    @Slot()
    def playSelection(self) -> None:
        self._preview_selection()

    @Slot(float, float)
    def streamRange(self, start: float, end: float) -> None:
        """Play start..end in the preview with FFmpeg's frames (no sound)."""
        self.preview.play(seconds=max(0.1, end - start), loop=False)

    # ── the source ──────────────────────────────────────────────────────────
    def _source_chosen(self, path: str) -> None:
        if os.path.normcase(path) != os.path.normcase(self.file_path):
            self.load_file(path)

    def _default_out(self, src: str) -> str:
        ext = os.path.splitext(src)[1] if self._copy_mode.get() else ".mp4"
        return self.suggest_output(src, "trimmed", ext or ".mp4")

    def _suggested_out(self) -> str:
        return self._default_out(self.file_path) if self.file_path else ""

    def load_file(self, path: str) -> bool:
        info = ff.try_probe(path)
        if info is None or not info.duration:
            dialogs.showerror(t("common.error"), t("common.no_input") + f"\n{path}")
            return False
        self.file_path = path
        if self._src_var.get() != path:
            self._src_var.set(path)
        video = info.video
        self.duration = video.duration if video is not None and video.duration else info.duration
        self._out_var.set(self._default_out(path))
        self.timeline.set_duration(self.duration, fps_of(path))
        self._last = (0.0, self.duration)
        self._set_marks(0.0, self.duration)
        self._scrub.set(0.0)
        self.preview.load(path, duration=self.duration, at=0.0)
        self.keyframes.load(path)
        self.keyframesChanged.emit()
        return True

    # ── the marks ───────────────────────────────────────────────────────────
    @staticmethod
    def _seconds(moment: Moment, default: float) -> float:
        try:
            return parse_time(moment.text)
        except ValueError:
            return default

    def span(self) -> tuple[float, float]:
        """(start, end) as typed - the whole video where one can't be read."""
        return self._seconds(self.start_mark, 0.0), self._seconds(self.end_mark, self.duration)

    def _set_marks(self, start: float, end: float) -> None:
        self._syncing = True
        try:
            self.start_mark.var.set(fmt_time(start))
            self.end_mark.var.set(fmt_time(end))
        finally:
            self._syncing = False
        self.timeline.set_range(start, end)
        self.lengthChanged.emit()

    def _typing(self, which: str) -> None:
        """A mark being typed: the timeline follows whenever it reads as a time."""
        if self._syncing or not self.duration:
            return
        try:
            start = parse_time(self.start_mark.text)
            end = parse_time(self.end_mark.text)
        except ValueError:
            return
        if end - start < MIN_PART:
            return
        self.timeline.set_range(start, end)
        self.lengthChanged.emit()
        at = start if which == "start" else end
        self._move_playhead(min(at, max(0.0, self.duration - MIN_PART)))

    def _apply_typed_times(self, which: str = "start") -> None:
        """A mark typed (Enter or leaving the field): kept inside the video, or put back."""
        try:
            s_sec = parse_time(self.start_mark.text)
            e_sec = parse_time(self.end_mark.text)
        except ValueError:
            self.log_line(t("trimmer.invalid_range_message"), "warn")
            last_start, last_end = self._last or (0.0, self.duration)
            self._set_marks(last_start, last_end)
            return
        s_sec = max(0.0, min(s_sec, max(0.0, self.duration - MIN_PART)))
        e_sec = max(s_sec + MIN_PART, min(e_sec, self.duration)) if self.duration else e_sec
        self._last = (s_sec, e_sec)
        self._set_marks(s_sec, e_sec)
        self._move_playhead(e_sec if which == "end" else s_sec)

    def _mark_here(self, which: str) -> None:
        """Set a mark (start or end) to the playhead."""
        moment = self.start_mark if which == "start" else self.end_mark
        moment.var.set(fmt_time(self.timeline.get_playhead()))
        self._apply_typed_times(which)

    def _move_playhead(self, at: float) -> None:
        self.timeline.set_playhead(at)
        self._scrub.set(self.timeline.get_playhead())
        if self.file_path:
            self.preview.show(at)

    def _dragged(self, start: float, end: float, playhead: float) -> None:
        """The timeline moved (dragged, a frame step, i / o): the marks and the frame follow."""
        old_start, old_end = self.span()
        self._set_marks(start, end)
        self._last = (start, end)
        if abs(start - old_start) > 1e-6:
            at = start
        elif abs(end - old_end) > 1e-6:
            at = min(end, max(0.0, self.duration - MIN_PART))
        else:
            at = playhead
        self._scrub.set(playhead)
        if self.file_path:
            self.preview.show(at)

    def _frame_shown(self, at: float) -> None:
        """While the preview plays, the playhead goes with it."""
        if self.preview.playing:
            self.timeline.set_playhead(at)
            self._scrub.set(at)

    def _snap_start(self) -> None:
        """Move the start mark to the nearest keyframe: the lossless cut starts exactly there."""
        start, _end = self.span()
        k = self.keyframes.nearest(start)
        if k is None:
            self.log_line(t("trimmer.no_keyframes_yet"), "warn")
            return
        self.start_mark.var.set(fmt_time(k))
        self._apply_typed_times("start")

    # ── the export options ──────────────────────────────────────────────────
    def flip_cut_out(self) -> None:
        self._cut_out.set(not self._cut_out.get())

    def mode_changed(self) -> None:
        """Cutting out always re-encodes (a lossless cut could only start on a keyframe)."""
        if self._cut_out.get():
            self._copy_mode.set(False)

    def crf_value(self) -> str:
        return (self._crf_var.get() or "18").strip()

    def fade_value(self) -> float:
        """The fade's length (0 when it isn't a number)."""
        try:
            return max(0.0, float(self._fade_var.get().strip().replace(",", ".") or 0))
        except ValueError:
            return 0.0

    # ── previews ────────────────────────────────────────────────────────────
    def _preview_selection(self) -> None:
        if not self.file_path:
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return
        start, end = self.span()
        self.selectionPlay.emit(start, end)

    # ── the export ──────────────────────────────────────────────────────────
    def _keep(self) -> tuple[float, float] | None:
        """(start, end) of the part to keep; None after saying the marks are wrong."""
        try:
            ss, end = parse_time(self.start_mark.text), parse_time(self.end_mark.text)
        except ValueError:
            ss, end = 0.0, 0.0
        if end - ss <= 0:
            dialogs.showerror(t("trimmer.invalid_range_error"), t("trimmer.invalid_range_message"))
            return None
        return ss, end

    def _run_trim(self) -> None:
        if not self.file_path:
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return
        self._apply_typed_times()
        marks = self._keep()
        if marks is None:
            return
        ss, end = marks
        out = self._out_var.get().strip() or self._default_out(self.file_path)
        copy = self._copy_mode.get()
        default_ext = os.path.splitext(self.file_path)[1] if copy else ".mp4"
        out = self.confirm_output(out, [self.file_path], default_ext=default_ext or ".mp4")
        if not out:
            return
        self._out_var.set(out)
        self.log.clear()
        container = os.path.splitext(out)[1].lstrip(".").lower()
        if self._cut_out.get():
            built = export.cut_out_cmd(self, (ss, end), out, container)
        elif copy:
            built = export.copy_cmd(self, (ss, end), out, container)
        else:
            built = export.encode_cmd(self, (ss, end), out, container)
        if built is None:
            return
        cmd, dur = built
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=dur,
            output=out,
            inputs=[self.file_path],
            name="Quick Trimmer",
        )
