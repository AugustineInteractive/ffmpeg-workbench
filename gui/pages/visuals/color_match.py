"""gui/pages/visuals/color_match.py - Colour Match

Match the colour and contrast of a clip to a reference clip or still.

Both files are sampled at several frames (downscaled RGB decoded by FFmpeg)
and the per-channel spatial mean and standard deviation are measured.  Each
channel is then remapped with ``lutrgb``:

    out = (in - src_mean) * (ref_std / src_std) + ref_mean

blended with the original by the chosen strength (Reinhard-style statistical
transfer, applied per RGB channel).  The "whole histogram" method instead maps
each channel's distribution onto the reference's (a 1D LUT), so shadows,
midtones and highlights each land where the reference has them.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Property, Signal, Slot

from core import tasks
from core.i18n import Labels, t
from core.ops import color_match as cm
from core.ops.shared import RenderJob
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.kit.widgets import ChoiceBox

METHODS = Labels(
    "color_match.methods",
    {
        cm.Method.SPREAD: "Average and spread (gentle)",
        cm.Method.HISTOGRAM: "Whole histogram (closer: shadows to highlights)",
    },
)


class ColourMatchPage(Page):
    TOOL = ToolId.COLOUR_MATCH
    statsChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        # (src_path, ref_path, what was measured of each)
        self._stats: tuple[str, str, cm.Analysis, cm.Analysis] | None = None
        self._analysing = False
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._inputs_changed)
        self.ref_row = FileBox(kind="visual", on_change=self._inputs_changed)
        self.compare = Compare()
        self.strength_var = DoubleVar(1.0)
        self.ch_vars: dict[str, BooleanVar] = {ch: BooleanVar(True) for ch in "RGB"}
        self.contrast_var = BooleanVar(True)
        self.method = ChoiceBox(
            METHODS, cm.Method.SPREAD, on_change=lambda _m: self._update_filter()
        )
        for var in (self.strength_var, self.contrast_var, *self.ch_vars.values()):
            var.trace_add("write", lambda *_: self._update_filter())
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores", "dnxhr"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "matched"))
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_channels(self) -> dict[str, object]:
        return dict(self.ch_vars)

    def _g_rows(self) -> list[dict[str, object]]:
        found = self._current()
        if found is None:
            return []
        s, r = found[0].stats, found[1].stats
        return [
            {
                "ch": ch,
                "clip": f"{s[ch][0]:6.1f} / {s[ch][1]:5.1f}",
                "ref": f"{r[ch][0]:6.1f} / {r[ch][1]:5.1f}",
            }
            for ch in "RGB"
        ]

    def _g_analysing(self) -> bool:
        return self._analysing

    channelVars = Property("QVariantMap", _g_channels, constant=True)  # type: ignore[assignment]
    statRows = Property("QVariantList", _g_rows, notify=statsChanged)  # type: ignore[assignment]
    analysing = Property(bool, _g_analysing, notify=statsChanged)  # type: ignore[assignment]

    @Slot(result=bool)
    def spread(self) -> bool:
        return self.method.value is cm.Method.SPREAD

    @Slot()
    def analyse(self) -> None:
        self._analyse()

    # ── behaviour ───────────────────────────────────────────────────────────
    def _inputs_changed(self, _path: str | None = None) -> None:
        src = self.src_row.path
        if src and src != self.compare.view_before.path:
            self.compare.load(src)
            if not self.out_row.path:
                self.out_row.set(self.suggest_output(src, "matched"))
        self.statsChanged.emit()
        self._update_filter()

    def _current(self) -> tuple[cm.Analysis, cm.Analysis] | None:
        if (
            self._stats
            and self._stats[0] == self.src_row.path
            and self._stats[1] == self.ref_row.path
        ):
            return self._stats[2], self._stats[3]
        return None

    def _current_stats(self) -> tuple[cm.Stats, cm.Stats] | None:
        found = self._current()
        return None if found is None else (found[0].stats, found[1].stats)

    def current_filter(self) -> str:
        found = self._current()
        if found is None:
            return ""
        src, ref = found
        channels = "".join(ch for ch, v in self.ch_vars.items() if v.get())
        if self.method.value is cm.Method.HISTOGRAM:
            return cm.build_histogram_filter(
                src.hist, ref.hist, strength=float(self.strength_var.get()), channels=channels
            )
        return cm.build_filter(
            src.stats,
            ref.stats,
            strength=float(self.strength_var.get()),
            channels=channels,
            contrast=self.contrast_var.get(),
        )

    def _update_filter(self) -> None:
        self.compare.set_filter(self.current_filter())

    def _analyse(self, then: Callable[[], object] | None = None) -> None:
        src, ref = self.src_row.path, self.ref_row.path
        if common.check_source(self, src, what="Clip to fix") is None:
            return
        if common.check_source(self, ref, what="Reference") is None:
            return
        if self._analysing:
            return
        self._analysing = True
        self.statsChanged.emit()
        self.log_line(t("log.color_match.extracting_colour_statistics"))

        def work() -> tuple[cm.Analysis, cm.Analysis]:
            return cm.analyse(src), cm.analyse(ref)

        def done(
            result: tuple[cm.Analysis, cm.Analysis] | None, error: BaseException | None = None
        ) -> None:
            self._analysing = False
            self.statsChanged.emit()
            if error is not None or result is None:
                self.log_tagged(None, t("color_match.analysis_failed_error", error=error), "error")
                dialogs.showerror(
                    t("common.error"), t("color_match.analysis_failed_error_2", error=error)
                )
                return
            self._stats = (src, ref, *result)
            self.statsChanged.emit()
            self.log_line(t("log.color_match.analysis_complete"))
            self._update_filter()
            if then is not None:
                then()

        tasks.submit(
            work, on_done=done, on_error=lambda exc: done(None, exc), name="ColourMatchAnalyse"
        )

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src, what="Clip to fix")
        if info is None:
            return
        if self._current_stats() is None:
            self._analyse(then=self._render)
            return
        chain = self.current_filter()
        if not chain:
            dialogs.showwarning(
                t("color_match.no_filter_title"), t("color_match.no_filter_message")
            )
            return
        out = common.output_for(self, self.out_row, src, "matched", inputs=[self.ref_row.path])
        if not out:
            return
        common.render(
            self,
            RenderJob(src=src, info=info, out=out, chain=chain, name="Colour Match"),
            encoder=self.encoder,
        )
