"""gui/pages/cutting/clip_looper.py - Clip Looper

Repeat a moment: plain loops, DJ-style stutters, loops that speed up each
time, or echoes that fade away - with the rest of the clip kept around it
if you like.  Each distinct loop is rendered once, then everything is
joined losslessly (audio encoded once at the end), so there is no drift or
quality loss however many repeats.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core.i18n import Labels, t
from core.ops import looper
from core.ops.shared import frame_rate
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.time_fields import Span, fps_of
from gui.kit.timeline import TimeRange
from gui.kit.var import BooleanVar, DoubleVar, StringVar

MODE_NAMES = Labels(
    "clip_looper.modes",
    {
        "simple": "Repeat",
        "stutter": "Stutter",
        "accel": "Speed up each time",
        "echo": "Echo",
    },
)
MODE_BLURBS = Labels(
    "clip_looper.mode_blurbs",
    {
        "simple": "Play the section several times in a row.",
        "stutter": "Rapid repeats of a tiny slice (DJ / glitch style).",
        "accel": "Every repeat plays faster than the last.",
        "echo": "Every repeat is darker and quieter, fading away.",
    },
)

Section = tuple[float, float, int, float, "float | None"]


def modes() -> list[tuple[str, str, str]]:
    """(code, name, what it does) for each mode, in the language in force."""
    return [(k, MODE_NAMES[k], MODE_BLURBS[k]) for k in MODE_NAMES]


class ClipLooperPage(Page):
    TOOL = ToolId.CLIP_LOOPER
    sectionPlay = Signal(float, float)

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self._info: ff.MediaInfo | None = None
        self._syncing = False
        self.preview = Preview()
        self.timeline = TimeRange(on_change=self._moved)
        self.pos_var = DoubleVar(0.0)
        self.mode_var = StringVar("simple")
        self.section = Span(end="2", source=self._source, here=self._here, on_change=self._typed)
        self.count_var = StringVar("4")
        self.slice_var = StringVar("0.15")
        self.factor_var = StringVar("1.3")
        self.fill_var = StringVar("")
        self.context_var = BooleanVar(True)
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1"))
        self.out_row = SaveBox(suggest=self._suggest)
        self.main_action = self._render

    def _source(self) -> str:
        return self.src_row.path

    def _here(self) -> float:
        return self.timeline.get_playhead()

    def _suggest(self) -> str:
        return self.suggest_output(self.src_row.path, "looped")

    # i / o (and the buttons): the section starts / ends at the frame shown
    def mark_in(self) -> None:
        self.section.start.use_here()

    def mark_out(self) -> None:
        self.section.end.use_here()

    def transport(self) -> TimeRange:
        return self.timeline

    # what the QML shows ────────────────────────────────────────────────────
    def _g_modes(self) -> list[dict[str, Any]]:
        return [{"value": k, "text": name, "blurb": blurb} for k, name, blurb in modes()]

    modeChoices = Property("QVariantList", _g_modes, constant=True)  # type: ignore[assignment]

    @Slot()
    def markIn(self) -> None:
        self.mark_in()

    @Slot()
    def markOut(self) -> None:
        self.mark_out()

    @Slot()
    def playSection(self) -> None:
        try:
            start, end = self.section.span(self.timeline.duration or None)
        except ValueError:
            return
        if self.src_row.path:
            self.sectionPlay.emit(start, end if end is not None else self.timeline.duration)

    @Slot(float, float)
    def streamRange(self, start: float, end: float) -> None:
        self.preview.play(seconds=max(0.1, end - start), loop=False)

    # the section and the timeline, kept together ────────────────────────────
    def _typed(self) -> None:
        if self._syncing or not self.timeline.duration:
            return
        try:
            start, end = self.section.span(self.timeline.duration)
        except ValueError:
            return
        self.timeline.set_range(start, end if end is not None else self.timeline.duration)

    def _moved(self, start: float, end: float, pos: float) -> None:
        self._syncing = True
        try:
            self.section.set(start, end)
        finally:
            self._syncing = False
        self.pos_var.set(pos)
        self.preview.show(pos)

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        dur = self._info.duration if self._info else 0.0
        self.timeline.set_duration(dur, fps_of(path))
        self.preview.load(path, dur, 0.0)
        self.section.end.set(min(2.0, dur))
        self._typed()
        if not self.out_row.path:
            self.out_row.set(self._suggest())

    # the render ────────────────────────────────────────────────────────────
    def _section(self, info: ff.MediaInfo) -> Section | None:
        """(start, end, repeats, speed-up, length to fill or None) from the fields;
        None after saying what's wrong."""
        mode = self.mode_var.get()
        fps = info.require_video().fps or 30.0
        try:
            start = self.section.start.seconds(0.0, t("muter.from")) or 0.0
            if mode == "stutter":
                end = start + common.number(
                    self.slice_var.get(), t("clip_looper.stutter_slice"), 1.0 / fps, 5
                )
            else:
                end = self.section.end.seconds(None, "To")
                if end is None:
                    raise ValueError(t("clip_looper.say_end"))
            count = int(common.number(self.count_var.get(), t("reverser.repeats_2"), 2, 200))
            factor = common.number(
                self.factor_var.get() or "1.3", t("clip_looper.speed_up"), 1.01, 4
            )
            fill = (
                common.number(self.fill_var.get(), t("clip_looper.fill_name"), 0.1, 36000)
                if self.fill_var.get().strip()
                else None
            )
            if not 0 <= start < end <= info.duration + 0.05:
                raise ValueError(t("reverser.section_outside"))
            if end - start < 1.0 / fps:
                raise ValueError(t("clip_looper.shorter_than_frame"))
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return None
        return start, min(end, info.duration), count, factor, fill

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        section = self._section(info) if info is not None else None
        if info is None or section is None:
            return
        start, end, count, factor, fill = section
        dur, mode, fps = info.duration, self.mode_var.get(), info.require_video().fps or 30.0
        out = common.output_for(self, self.out_row, src, "looped")
        if not out:
            return
        units = looper.loop_units(mode, count, factor)
        if mode == "accel":  # stop once a repeat is shorter than a frame
            units = [u for u in units if (end - start) / u[0] >= 1.0 / fps] or units[:1]
        w, h = common.even_size(info)
        container = common.container_of(out)
        keep = self.context_var.get()
        if fill is not None and mode in ("simple", "stutter"):  # repeat until it lasts *fill*
            pieces = looper.fill_plan(start, end, dur, fill, keep_context=keep)
        else:
            pieces = looper.plan(start, end, dur, units, keep_context=keep)
        total = looper.output_length(pieces)
        job = looper.LoopJob(
            src=src,
            pieces=pieces,
            base_vf=looper.base_filter(w, h, frame_rate(info)),
            venc=self.encoder.video_encode(container),
            container=container,
            audio=info.has_audio,
            total=total,
        )
        self.log_line(
            t(
                "clip_looper.units_repeats_of_end_total_total",
                units=looper.loop_count(pieces),
                end=ff.format_time(end - start),
                total=ff.format_time(total),
            )
        )
        common.queue_job(
            self,
            common.Job(name="Clip Looper", out=out, work=job.run, duration=total, inputs=[src]),
        )
