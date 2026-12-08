"""gui/pages/cutting/rotate_flip.py - Rotate & Flip

Turn sideways phone videos the right way up, mirror selfies, and so on.

* Lossless (default for MP4/MOV/MKV): only the orientation flag (display
  matrix) changes - instant, no quality loss, audio and every track kept.
  Players, browsers, phones and editors all honour it.
* Re-encode: the pixels are actually rotated, for software that ignores
  orientation flags.  Uses the chosen encoder; audio is copied.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import outputs
from core.i18n import t, t_or
from core.ops.rotate_flip import (
    LOSSLESS_CONTAINERS,
    RotateBatch,
    batch_extension,
    lossless_cmd,
    reencode_chain,
)
from core.ops.shared import RenderJob
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, DoubleVar, IntVar, StringVar

ROTATIONS = [
    (0, "rotate_flip.no_rotation"),
    (90, "rotate_flip.clockwise"),
    (180, "rotate_flip.half_turn"),
    (270, "rotate_flip.anticlockwise"),
]


class RotateFlipPage(Page):
    TOOL = ToolId.ROTATE_AND_FLIP
    infoChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self._info: ff.MediaInfo | None = None
        self._info_text = ""
        self.compare = Compare()
        self.rot_var = IntVar(90)
        self.hflip_var = BooleanVar(False)
        self.vflip_var = BooleanVar(False)
        self.tilt_var = DoubleVar(0.0)
        self.lossless_var = BooleanVar(True)
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores"))
        self.out_row = SaveBox(suggest=self._suggested)
        for var in (self.rot_var, self.hflip_var, self.vflip_var, self.tilt_var):
            var.trace_add("write", lambda *_: self._changed())
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_rotations(self) -> list[dict[str, Any]]:
        return [{"value": deg, "text": t(key)} for deg, key in ROTATIONS]

    def _g_info(self) -> str:
        return self._info_text

    rotations = Property("QVariantList", _g_rotations, constant=True)  # type: ignore[assignment]
    infoText = Property(str, _g_info, notify=infoChanged)  # type: ignore[assignment]

    @Slot()
    def renderMany(self) -> None:
        self._render_many()

    # ────────────────────────────────────────────────────────────────────────
    def _suggest(self, src: str) -> str:
        return self.suggest_output(src, "rotated") if src else ""

    def _suggested(self) -> str:
        return self._suggest(self.src_row.path)

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        self._info_text = ""
        if self._info is not None and self._info.video is not None:
            v = self._info.require_video()
            w, h = v.display_size
            flag = t("rotate_flip.flag_note", deg=v.rotation) if v.rotation else ""
            self._info_text = t("rotate_flip.w_h_as_displayed_flag", w=w, h=h, flag=flag)
        self.infoChanged.emit()
        self.compare.load(path)
        self._changed()
        if not self.out_row.path:
            self.out_row.set(self._suggest(path))

    def _straighten(self) -> tuple[float, int, int] | None:
        """The straightening (degrees, width, height as displayed), or None."""
        tilt = float(self.tilt_var.get())
        if abs(tilt) < 0.01 or self._info is None or self._info.video is None:
            return None
        return (tilt, *common.even_size(self._info))

    def _changed(self) -> None:
        self.compare.set_filter(
            reencode_chain(
                self.rot_var.get(), self.hflip_var.get(), self.vflip_var.get(), self._straighten()
            )
        )

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        rot, hf, vf = self.rot_var.get(), self.hflip_var.get(), self.vflip_var.get()
        out = common.output_for(self, self.out_row, src, "rotated")
        if not out:
            return
        tilt = self._straighten()
        if self.lossless_var.get() and tilt is not None:
            self.log_line(
                t_or(
                    "rotate_flip.straighten_reencodes",
                    "Straightening turns the pixels themselves - re-encoding.",
                ),
                "warn",
            )
        elif self.lossless_var.get():
            if common.container_of(out) not in LOSSLESS_CONTAINERS:
                self.log_line(t("rotate_flip.lossless_rotation_needs_an_mp4_mov_or"), "warn")
            else:
                cmd = lossless_cmd(src, out, info.require_video().rotation, rot, hf, vf)
                self.run_ffmpeg(
                    cmd,
                    on_done=lambda rc: self.show_result(rc, out),
                    duration=info.duration or None,
                    output=out,
                    inputs=[src],
                    name="Rotate & Flip",
                )
                return
        common.render(
            self,
            RenderJob(
                src=src,
                info=info,
                out=out,
                chain=reencode_chain(rot, hf, vf, tilt),
                name="Rotate & Flip",
            ),
            encoder=self.encoder,
        )

    def _render_many(self, paths: Sequence[str] = ()) -> None:
        """The same turn for several files, each saved next to its original."""
        paths = paths or dialogs.ask_open_many("video", title=t("rotate_flip.several"))
        if not paths:
            return
        lossless = bool(self.lossless_var.get()) and abs(float(self.tilt_var.get())) < 0.01
        jobs: list[tuple[str, str]] = []
        for src in paths:
            out = self.suggest_output(src, "rotated", batch_extension(src, lossless))
            jobs.append((src, outputs.unique_path(out)))
        batch = RotateBatch(
            jobs=jobs,
            rot_cw=self.rot_var.get(),
            hflip=self.hflip_var.get(),
            vflip=self.vflip_var.get(),
            venc=self.encoder.video_encode("mp4"),
            tilt=float(self.tilt_var.get()),
            lossless=lossless,
        )
        self.log_line(t("rotate_flip.several_queued", n=len(jobs)))
        common.queue_job(
            self,
            common.Job(
                name="Rotate & Flip",
                out=os.path.dirname(jobs[0][1]),
                work=batch.run,
                inputs=list(paths),
            ),
        )
