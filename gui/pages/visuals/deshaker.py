"""gui/pages/visuals/deshaker.py - Deshaker

Two-pass stabilisation with vid.stab (vidstabdetect -> vidstabtransform),
run as one queued job with progress and cancel.  Falls back to FFmpeg's
single-pass ``deshake`` filter when the FFmpeg build has no vid.stab.
Optionally renders a side-by-side comparison (original | stabilised).  The
motion analysis is kept: another try with different smoothing, zoom, edges or
sharpening goes straight to the second pass.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Property, Signal

from core.i18n import Choices, t
from core.ops import deshake as ds
from core.ops.shared import keep_audio_args
from core.queue_manager import Hooks
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.var import BooleanVar, IntVar, StringVar

ZOOM_MODES = Choices(
    "deshaker.zoom_modes",
    {
        "Auto zoom to hide borders (recommended)": 1,
        "Adaptive zoom (zooms only when needed)": 2,
        "No automatic zoom": 0,
    },
)
EDGE_MODES = Choices(
    "deshaker.edge_modes", {"Keep previous frame at edges": "keep", "Black edges": "black"}
)


class DeshakerPage(Page):
    TOOL = ToolId.DESHAKER
    statusChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._status = ""
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.preview = Preview()
        self.smooth_var = IntVar(15)
        self.shake_var = IntVar(5)
        self.accuracy_var = IntVar(15)
        self.zoom_mode = StringVar(next(iter(ZOOM_MODES)))
        self.zoom_var = StringVar("0")
        self.edge_var = StringVar(next(iter(EDGE_MODES)))
        self.tripod_var = BooleanVar(False)
        self.sharpen_var = BooleanVar(True)
        self.compare_var = BooleanVar(False)
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores", "dnxhr"))
        self.out_row = SaveBox(
            suggest=lambda: self.suggest_output(self.src_row.path, "stabilised")
        )
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_zooms(self) -> list[str]:
        return list(ZOOM_MODES)

    def _g_edges(self) -> list[str]:
        return list(EDGE_MODES)

    def _g_status(self) -> str:
        return self._status

    zoomChoices = Property("QVariantList", _g_zooms, constant=True)  # type: ignore[assignment]
    edgeChoices = Property("QVariantList", _g_edges, constant=True)  # type: ignore[assignment]
    status = Property(str, _g_status, notify=statusChanged)  # type: ignore[assignment]

    def _set_status(self, text: str) -> None:
        self._status = text
        self.statusChanged.emit()

    # ── behaviour ───────────────────────────────────────────────────────────
    def _source_changed(self, path: str) -> None:
        self.preview.load(path)
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "stabilised"))

    def _settings(self, zoom: float) -> ds.Stabilise:
        return ds.Stabilise(
            shakiness=int(self.shake_var.get()),
            accuracy=int(self.accuracy_var.get()),
            smoothing=int(self.smooth_var.get()),
            zoom_mode=ZOOM_MODES.get(self.zoom_mode.get(), 1),
            zoom=zoom,
            edges=EDGE_MODES.get(self.edge_var.get(), "keep"),
            tripod=self.tripod_var.get(),
            sharpen=self.sharpen_var.get(),
            compare=self.compare_var.get(),
        )

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        try:
            zoom = common.number(self.zoom_var.get() or "0", t("deshaker.extra_zoom_2"), -50, 100)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = common.output_for(self, self.out_row, src, "stabilised")
        if not out:
            return
        settings = self._settings(zoom)
        two_pass = ds.vidstab_available()
        if not two_pass:
            self.log_line(t("deshaker.this_ffmpeg_build_has_no_vid_stab"), "warn")
        container = common.container_of(out)
        duration = info.duration or None
        kept = ds.analysis_path(src, settings) if two_pass else None
        reuse = kept is not None and os.path.isfile(kept)
        job = ds.DeshakeJob(
            src=src,
            settings=settings,
            two_pass=two_pass,
            venc=self.encoder.video_encode(container),
            audio=keep_audio_args(info, container),
            duration=duration,
            analysis=kept,
        )
        if reuse:
            status = t("deshaker.status_reusing")
        else:
            status = t("deshaker.status_two_pass") if two_pass else t("deshaker.status_one_pass")
        common.queue_job(
            self,
            common.Job(name="Deshaker", out=out, work=job.run, duration=duration, inputs=[src]),
            hooks=Hooks(on_start=lambda _tid: self._set_status(status)),
        )
