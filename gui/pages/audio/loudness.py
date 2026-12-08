"""gui/pages/audio/loudness.py - Loudness Normalizer

Measure and normalise loudness to a standard (EBU R128 / streaming targets) with
a proper two-pass loudnorm: one exact gain for the whole file, true-peak limited,
back at the source sample rate.  Works on audio files and videos (picture and
other tracks kept).  "Analyse" just reports the current loudness.  A file with
several sound tracks can have every track normalised at once, each measured on
its own.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Property, Slot

from core import ffmpeg as ff
from core import loudness as ln
from core import tasks
from core.i18n import Labels, t
from core.ops import loudness as lo
from core.ops.shared import audio_filter_cmd
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.note import ChoiceList, Note
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import StringVar

if TYPE_CHECKING:
    from core.queue_manager import TaskContext


#: how ln.TARGETS is shown (in the current language)
TARGET_LABELS = Labels("loudness.targets", {k: v.label for k, v in ln.TARGETS.items()})


class LoudnessPage(Page):
    TOOL = ToolId.LOUDNESS_NORMALIZER

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, kind="media", on_change=self._source_changed)
        self.preset_var = StringVar(TARGET_LABELS["youtube"])
        self.preset_var.trace_add("write", lambda *_: self._preset())
        self.i_var = StringVar("-16")
        self.tp_var = StringVar("-1.5")
        self.lra_var = StringVar("11")
        self.track_var = StringVar()
        self.tracks = ChoiceList()
        self.report = Note()
        self.out_row = SaveBox(
            kind="media", suggest=lambda: self.suggest_output(self.src_row.path, "normalised")
        )
        self.main_action = self._render

    def _g_targets(self) -> list[str]:
        return list(TARGET_LABELS.values())

    targetChoices = Property("QVariantList", _g_targets, constant=True)  # type: ignore[assignment]

    def _preset(self) -> None:
        key = TARGET_LABELS.code_of(self.preset_var.get(), "youtube")
        _l, i, tp, lra = ln.TARGETS[key]
        self.i_var.set(f"{i:g}")
        self.tp_var.set(f"{tp:g}")
        self.lra_var.set(f"{lra:g}")

    def _source_changed(self, path: str) -> None:
        info = ff.try_probe(path)
        tracks = (
            [
                f"Track {i + 1}: {a.codec}, {a.channels} ch, {a.sample_rate} Hz"
                + (f" [{a.language}]" if a.language else "")
                for i, a in enumerate(info.audio_streams)
            ]
            if info
            else []
        )
        every = [t("loudness.every_track")] if len(tracks) > 1 else []
        self.tracks.set([*tracks, *every] or ["(no audio)"])
        self.track_var.set(tracks[0] if tracks else "(no audio)")
        self.report.set("")
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "normalised"))

    def _targets(self) -> tuple[float, float, float]:
        return (
            common.number(self.i_var.get(), t("loudness.loudness"), -70, -5),
            common.number(self.tp_var.get(), t("exporter.true_peak_2"), -9, 0),
            common.number(self.lra_var.get(), t("loudness.range"), 1, 50),
        )

    def _streams(self, info: ff.MediaInfo) -> list[int]:
        """The sound tracks chosen: one, or every track."""
        if self.track_var.get() == t("loudness.every_track"):
            return list(range(len(info.audio_streams)))
        return [max(0, self.tracks.index(self.track_var.get()))]

    @Slot()
    def analyse(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src, need_video=False)
        if info is None:
            return
        streams = self._streams(info)
        self.report.set_busy(True)

        def measure_all() -> list[ln.Measurement]:
            return [ln.measure(src, -16, -1.5, 11, stream=n) for n in streams]

        def line(n: int, m: ln.Measurement) -> str:
            text = t(
                "loudness.integrated_input_i_1f_lufs_true_peak",
                input_i=m.input_i,
                input_tp=m.input_tp,
                input_lra=m.input_lra,
            )
            return t("loudness.track_n", n=n + 1) + "   " + text if len(streams) > 1 else text

        def done(found: list[ln.Measurement]) -> None:
            self.report.set_busy(False)
            self.report.set("\n".join(map(line, streams, found)))

        def failed(exc: BaseException) -> None:
            self.report.set_busy(False)
            dialogs.showerror(t("common.error"), t("loudness.measurement_failed_exc", exc=exc))

        tasks.submit(measure_all, on_done=done, on_error=failed, name="LoudnessMeasure")

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src, need_video=False)
        if info is None:
            return
        if not info.has_audio:
            dialogs.showwarning(t("common.warning"), t("voice_changer.this_file_has_no_audio"))
            return
        try:
            i, tp, lra = self._targets()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = common.output_for(self, self.out_row, src, "normalised")
        if not out:
            return
        streams = self._streams(info)
        if len(streams) > 1 and not lo.holds_several_tracks(out):
            dialogs.showwarning(t("common.warning"), t("loudness.one_track_file"))
            return
        rates = [info.audio_streams[n].sample_rate or 48000 for n in streams]
        dur = info.duration or None

        def work(_p: object, _c: object, ctx: TaskContext) -> int:
            ctx.log(t("loudness.pass_1_of_2_measuring"))
            filters: list[str] = []
            for k, n in enumerate(streams):
                part = (0.45 * k / len(streams), 0.45 * (k + 1) / len(streams))
                m = ln.measure(src, i, tp, lra, stream=n, ctx=ctx.span(*part))
                ctx.log(
                    (t("loudness.track_n", n=n + 1) + "   " if len(streams) > 1 else "")
                    + t(
                        "loudness.measured_input_i_1f_lufs_peak_input",
                        input_i=m.input_i,
                        input_tp=m.input_tp,
                    )
                )
                filters.append(ln.normalise_filter(i, tp, lra, m, rates[k]))
            ctx.log(t("loudness.pass_2_of_2_normalising"))
            if len(streams) > 1:
                cmd = lo.all_tracks_cmd(src, filters, ctx.output(), info.has_video)
            else:
                cmd = audio_filter_cmd(src, filters[0], ctx.output(), info, stream=streams[0])
            ctx.span(0.45, 1.0).run(cmd, duration=dur)
            return 0

        common.queue_job(
            self, common.Job(name="Loudness", out=out, work=work, duration=dur, inputs=[src])
        )
