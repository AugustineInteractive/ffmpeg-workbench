"""gui/pages/audio/silence.py - Silence Remover

Jump-cut away the pauses in talks, lectures and podcasts.  Silences are found
with silencedetect (threshold, minimum length, padding kept around speech); the
cuts are snapped to video frame boundaries and done in one exact pass, keeping
picture and sound in sync.  The pauses can instead be kept and sped up (2, 4 or
8 times), for a time-lapse feel that doesn't jump.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import TYPE_CHECKING

from PySide6.QtCore import Slot

from core import ffmpeg as ff
from core import tasks
from core.i18n import t
from core.ops import silence as sil
from core.ops.shared import AUDIO_ONLY_EXTS
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.note import Note
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import StringVar
from gui.kit.widgets import ChoiceBox

if TYPE_CHECKING:
    from core.queue_manager import TaskContext


def pause_labels() -> dict[sil.Pauses, str]:
    """How each sil.Pauses is shown (in the current language)."""
    return {p: t(f"silence.pauses.{p.value}") for p in sil.Pauses}


class SilencePage(Page):
    TOOL = ToolId.SILENCE_REMOVER

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self.src_row = FileBox(self.src_var, kind="media", on_change=self._source_changed)
        self.thr_var = StringVar("-35")
        self.min_var = StringVar("0.6")
        self.pad_var = StringVar("0.15")
        self.pauses = ChoiceBox(pause_labels(), sil.Pauses.CUT)
        self.report = Note()
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1"))
        self.out_row = SaveBox(
            kind="media", suggest=lambda: self.suggest_output(self.src_row.path, "tight")
        )
        self.main_action = self._render

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        self.report.set("")
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "tight"))

    def _params(self) -> tuple[float, float, float]:
        return (
            common.number(self.thr_var.get(), t("silence.silence_threshold"), -90, -5),
            common.number(self.min_var.get(), t("silence.shortest_pause"), 0.05, 60),
            common.number(self.pad_var.get(), t("silence.keep_around_speech"), 0, 5),
        )

    def _detect(
        self,
        src: str,
        info: ff.MediaInfo,
        params: tuple[float, float, float],
        runner: Callable[[list[str]], ff.RunResult],
    ) -> list[tuple[float, float]]:
        thr, min_s, pad = params
        return sil.find_zones(src, info, thr, min_s, pad, runner)

    # ── Analyse: how much would go ──────────────────────────────────────────
    def _analyse_failed(self, exc: BaseException) -> None:
        self.report.set_busy(False)
        dialogs.showerror(t("common.error"), str(exc))

    @Slot()
    def analyse(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src, need_video=False)
        if info is None:
            return
        try:
            params = self._params()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        self.report.set_busy(True)

        def work() -> list[sil.Span]:
            return self._detect(src, info, params, lambda c: ff.run(c, tail=100000))

        def done(zones: list[sil.Span]) -> None:
            self.report.set_busy(False)
            kept = sum(b - a for a, b in zones)
            self.report.set(
                t(
                    "silence.zones_parts_kept_kept_of_duration_removes",
                    zones=len(zones),
                    kept=ff.format_time(kept),
                    duration=ff.format_time(info.duration),
                    duration2=ff.format_time(info.duration - kept),
                )
            )

        tasks.submit(work, on_done=done, on_error=self._analyse_failed, name="SilenceDetect")

    # ── the render ──────────────────────────────────────────────────────────
    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src, need_video=False)
        if info is None:
            return
        if not info.has_audio:
            dialogs.showwarning(t("common.warning"), t("silence.this_file_has_no_audio_to_analyse"))
            return
        try:
            params = self._params()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = common.output_for(self, self.out_row, src, "tight")
        if not out:
            return
        container = common.container_of(out)
        audio_only = not info.has_video or out.lower().endswith(AUDIO_ONLY_EXTS)
        venc = None if audio_only else self.encoder.video_encode(container)
        pauses = self.pauses.value
        fps = info.require_video().fps if info.has_video and info.video else 0.0

        def work(_p: object, _c: object, ctx: TaskContext) -> int:
            tmp = ctx.tempdir()
            zones = self._detect(
                src,
                info,
                params,
                lambda c: ctx.span(0.0, 0.25).run(c, duration=info.duration, tail=200000),
            )
            if not zones:
                raise RuntimeError(
                    "Everything is below the silence threshold - try a lower dB value."
                )
            graph, length = sil.pauses_graph(zones, info.duration, pauses, not audio_only, fps)
            ctx.log(
                t(
                    "silence.keeping_zones_parts_kept_of_duration",
                    zones=len(zones),
                    kept=ff.format_time(sum(b - a for a, b in zones)),
                    duration=ff.format_time(info.duration),
                )
            )
            if pauses.speed is not None:
                ctx.log(t("silence.pauses_sped_up", length=ff.format_time(length)))
            with open(os.path.join(tmp, "cuts.txt"), "w", encoding="utf-8") as fh:
                fh.write(graph)
            if venc is not None and venc.filter_suffix:
                raise RuntimeError("Choose a software or NVENC/QSV encoder for this tool.")
            cmd = sil.tighten_cmd(src, "cuts.txt", ctx.output(), venc, container)
            ctx.span(0.25, 1.0).run(cmd, duration=length, cwd=tmp)
            return 0

        common.queue_job(
            self,
            common.Job(
                name="Silence Remover", out=out, work=work, duration=info.duration, inputs=[src]
            ),
        )
