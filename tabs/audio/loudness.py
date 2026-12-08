"""
tabs/audio/loudness.py  -  Loudness Normalizer

Measure and normalise loudness to a standard (EBU R128 / streaming
targets) with a proper two-pass loudnorm: one exact gain for the whole
file, true-peak limited, back at the source sample rate.  Works on audio
files and videos (picture and other tracks kept).  "Analyse" just reports
the current loudness.  A file with several sound tracks can have every
track normalised at once, each measured on its own.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from core import ffmpeg as ff
from core import loudness as ln
from core import tasks
from core.i18n import Labels, t, t_or
from core.ops import loudness as lo
from core.ops.shared import audio_filter_cmd
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, BaseTab
from tabs.kit.reorder import keep_order
from tabs.widgets import FileRow, save_section, scroll_body

if TYPE_CHECKING:
    from core.queue_manager import TaskContext


#: how ln.TARGETS is shown (in the current language)
TARGET_LABELS = Labels("loudness.targets", {k: v.label for k, v in ln.TARGETS.items()})


class LoudnessNormTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.src_var = tk.StringVar()
        self._build_ui()

    def _build_ui(self) -> None:
        self.make_header(self, t("tab.loudness_normalizer"), t("loudness.subtitle"), icon="📢")
        body = scroll_body(self)
        self.src_row = FileRow(
            body,
            t("common.source_video"),
            self.src_var,
            kind="media",
            on_change=self._source_changed,
        )
        self.src_row.pack(fill="x", padx=px(20), pady=px(10, 4))
        opt = tk.LabelFrame(body, text=t("downsizer.target"), padx=px(12), pady=px(8))
        opt.pack(fill="x", padx=px(20), pady=px(4))
        self.preset_var = tk.StringVar(value=TARGET_LABELS["youtube"])
        pb = ttk.Combobox(
            opt,
            textvariable=self.preset_var,
            values=list(TARGET_LABELS.values()),
            state="readonly",
            width=56,
        )
        pb.grid(row=0, column=0, columnspan=6, sticky="w")
        pb.bind("<<ComboboxSelected>>", lambda _e: self._preset())
        self.i_var, self.tp_var, self.lra_var = (
            tk.StringVar(value="-16"),
            tk.StringVar(value="-1.5"),
            tk.StringVar(value="11"),
        )
        for col, (label, var) in enumerate(
            (
                ("Loudness (LUFS)", self.i_var),
                (t_or("loudness.true_peak_dbtp", "True peak (dBTP)"), self.tp_var),
                ("Range (LU)", self.lra_var),
            )
        ):
            tk.Label(opt, text=label).grid(row=1, column=col * 2, sticky="w", pady=px(4))
            tk.Entry(opt, textvariable=var, width=7).grid(
                row=1, column=col * 2 + 1, sticky="w", padx=px(4, 12)
            )
        self.track_var = tk.StringVar()
        self.track_box = ttk.Combobox(opt, textvariable=self.track_var, state="readonly", width=40)
        keep_order(self.track_box)  # a file's tracks, read by position
        self.form_row(opt, 2, t("loudness.audio_track"), self.track_box)
        self.report = tk.Label(
            body, text="", fg=CLR["accent"], font=(MONO_FONT, 10), justify="left"
        )
        self.report.pack(anchor="w", padx=px(24), pady=px(4))
        self.out_row = save_section(
            body,
            t("common.output_file"),
            kind="media",
            suggest=lambda: self.suggest_output(self.src_row.path, "normalised"),
        )
        row = tk.Frame(body)
        row.pack(pady=px(8))
        self.btn_analyse = tk.Button(
            row,
            text=t("loudness.analyse"),
            font=(UI_FONT, 11, "bold"),
            width=14,
            command=self._analyse,
        )
        self.btn_analyse.pack(side="left", padx=px(6))
        self.btn_render = self.make_render_btn(row, t("loudness.normalise"), self._render, width=18)
        self.btn_render.pack(side="left", padx=px(6))
        self.console = self.make_console_block(body, height=6)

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
        self.track_box.config(values=[*tracks, *every] or ["(no audio)"])
        self.track_var.set(tracks[0] if tracks else "(no audio)")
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
        values = list(self.track_box.cget("values"))
        return [values.index(self.track_var.get()) if self.track_var.get() in values else 0]

    def _analyse(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src, need_video=False)
        if info is None:
            return
        streams = self._streams(info)
        self.btn_analyse.config(state="disabled", text=t("loudness.measuring"))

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
            self.btn_analyse.config(state="normal", text=t("loudness.analyse"))
            self.report.config(text="\n".join(map(line, streams, found)))

        def failed(exc: BaseException) -> None:
            self.btn_analyse.config(state="normal", text=t("loudness.analyse"))
            messagebox.showerror(
                t("common.error"), t("loudness.measurement_failed_exc", exc=exc), parent=self
            )

        tasks.submit(
            measure_all,
            on_done=done,
            on_error=failed,
            name="LoudnessMeasure",
        )

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src, need_video=False)
        if info is None:
            return
        if not info.has_audio:
            messagebox.showwarning(
                t("common.warning"), t("voice_changer.this_file_has_no_audio"), parent=self
            )
            return
        try:
            i, tp, lra = self._targets()
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        out = common.output_for(self, self.out_row, src, "normalised")
        if not out:
            return
        streams = self._streams(info)
        if len(streams) > 1 and not lo.holds_several_tracks(out):
            messagebox.showwarning(t("common.warning"), t("loudness.one_track_file"), parent=self)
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
            self,
            common.Job(name="Loudness", out=out, work=work, duration=dur, inputs=[src]),
            btn=self.btn_render,
            console=self.console,
        )
