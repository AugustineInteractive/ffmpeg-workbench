"""gui/pages/social/frame_extractor.py - Frame Extractor

Pull stills out of a video - scrub the preview to find the frame you want.

  1. This frame   - the frame under the preview slider (or a typed time)
  2. Every N sec  - frames at a regular interval across a range
  3. Scene starts - the first frame of every scene (minimum scene length
                    respected, first scene included)
  4. Contact sheet - a grid of evenly spaced frames, each labelled with its
                    own timestamp, with a header line

Formats: PNG, JPEG and WebP (quality 1-100 means what it says), TIFF.
Image sets go to a fresh folder per run, so earlier exports are never mixed
with or overwritten by new ones.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Property, Slot

from core import ffmpeg as ff
from core.i18n import Labels, t, t_or
from core.ops import contact_sheet as cs
from core.ops import frame_extractor as fe
from core.ops.frame_extractor import quality_args
from core.outputs import default_output_folder, fresh_folder, unique_path
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import FileBox, FolderBox, Page
from gui.kit.preview import Preview
from gui.kit.time_fields import Moment, Span
from gui.kit.timeline import snap
from gui.kit.var import BooleanVar, DoubleVar, IntVar, StringVar

FORMATS = Labels(
    "frame_extractor.formats",
    {"png": "PNG (lossless)", "jpg": "JPEG", "webp": "WebP", "tiff": "TIFF (print)"},
)
MODES = Labels(
    "frame_extractor.modes",
    {
        "single": "This frame",
        "interval": "Every N seconds",
        "scenes": "Scene starts",
        "sheet": "Contact sheet",
    },
)


class FrameExtractorPage(Page):
    TOOL = ToolId.FRAME_EXTRACTOR

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self._syncing = False
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.preview = Preview(480, 270)
        self.pos_var = DoubleVar(0.0)
        self.mode_var = StringVar("single")
        self.moment = Moment("0", source=lambda: self.src_row.path, on_change=self._time_typed)
        self.sharp_var = BooleanVar(False)
        self.every_var = StringVar("1")
        self.part = Span(
            end_hint=t_or("hint.empty_end", "(empty = end)"),
            here=lambda: float(self.pos_var.get()),
        )
        self.scene_var = DoubleVar(0.3)
        self.min_scene_var = StringVar("2")
        self.cols_var, self.rows_var, self.tile_w_var = (
            StringVar("5"),
            StringVar("4"),
            StringVar("320"),
        )
        self.stamp_var = BooleanVar(True)
        self.fmt_var = StringVar(FORMATS["png"])
        self.quality_var = IntVar(92)
        self.dir_var = StringVar()
        self.folder_row = FolderBox(self.dir_var)
        self.pos_var.trace_add("write", lambda *_: self._moved())
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_modes(self) -> list[dict[str, str]]:
        return [{"value": k, "text": v} for k, v in MODES.items()]

    def _g_formats(self) -> list[str]:
        return list(FORMATS.values())

    modeChoices = Property("QVariantList", _g_modes, constant=True)  # type: ignore[assignment]
    formatChoices = Property("QVariantList", _g_formats, constant=True)  # type: ignore[assignment]

    @Slot(int, int)
    def stepBy(self, frames: int, seconds: int) -> None:
        """The ◀ ▶ buttons (and , . keys): a frame or a second either way."""
        fps = self._fps()
        at = float(self.pos_var.get()) + seconds
        at = snap(at, fps, frames)
        dur = self._info.duration if self._info else 0.0
        self.pos_var.set(max(0.0, min(at, max(0.0, dur - 1.0 / fps)) if dur else at))

    @Slot()
    def openSaveFolder(self) -> None:
        self.openFolder(self.dir_var.get().strip())

    # ── interaction ──────────────────────────────────────────────────────────
    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        dur = self._info.duration if self._info else 0.0
        self.preview.load(path, dur, min(dur * 0.1, 10.0))
        self.pos_var.set(min(dur * 0.1, 10.0))
        self._moved()
        if not self.dir_var.get().strip():
            self.dir_var.set(default_output_folder(path))

    def _fps(self) -> float:
        return (self._info.require_video().fps if self._info and self._info.video else 0) or 30.0

    def _moved(self) -> None:
        """The slider moved (or a time was typed): the frame there, and its time."""
        pos = float(self.pos_var.get())
        if not self._syncing:
            self._syncing = True
            self.moment.set(pos)
            self._syncing = False
        self.preview.show(pos)

    def _time_typed(self) -> None:
        if self._syncing:
            return
        try:
            pos = self.moment.seconds()
        except ValueError:
            return
        if pos is None:
            return
        self._syncing = True  # the typed text stays as typed
        self.pos_var.set(pos)
        self._syncing = False

    # ── render ───────────────────────────────────────────────────────────────
    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        self._info = info
        ext = FORMATS.code_of(self.fmt_var.get(), "png")
        q = quality_args(ext, self.quality_var.get())
        folder = self.dir_var.get().strip() or os.path.dirname(src)
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as exc:
            dialogs.showerror(
                t("common.error"),
                t("frame_extractor.cannot_use_folder_exc", folder=folder, exc=exc),
            )
            return
        base = os.path.splitext(os.path.basename(src))[0]
        how = {
            "single": self._single,
            "interval": self._interval,
            "scenes": self._scenes,
        }.get(self.mode_var.get(), self._sheet)
        try:
            how(src, info, folder, base, ext, q)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))

    def _single(
        self, src: str, info: ff.MediaInfo, folder: str, base: str, ext: str, q: list[str]
    ) -> None:
        at = self.moment.seconds(0.0, t("frame_extractor.time_2")) or 0.0
        at = max(0.0, min(at, max(0.0, info.duration - 1.0 / self._fps())))
        stamp = ff.format_time(at).replace(":", "-")
        out = unique_path(os.path.join(folder, f"{base}_{stamp}.{ext}"))
        if self.sharp_var.get():  # look either side for a less blurred frame first
            job = fe.SharpestFrame(src=src, at=at, duration=info.duration, out=out, quality=(*q,))
            common.queue_job(
                self, common.Job(name="Frame Extractor", out=out, work=job.run, inputs=[src])
            )
            return
        self.run_ffmpeg(
            fe.single_cmd(src, at, out, q),
            on_done=lambda rc: self.show_result(rc, out),
            duration=0.1,
            output=out,
            inputs=[src],
            name="Frame Extractor",
        )

    def _interval(
        self, src: str, info: ff.MediaInfo, folder: str, base: str, ext: str, q: list[str]
    ) -> None:
        every = common.number(self.every_var.get(), t("frame_extractor.every"), 0.01, 3600)
        start, until = self.part.span(info.duration)
        end = info.duration if until is None else until
        out_dir = fresh_folder(folder, f"{base} frames")
        # image2 patterns treat every '%' as a format code - escape real ones
        pattern = os.path.join(out_dir, base).replace("%", "%%") + f"_%05d.{ext}"
        cmd = fe.interval_cmd(src, (start, end), every, self._fps(), pattern, q)
        self.log_line(
            t("frame_extractor.one_frame_every_every_g_s_out", every=every, out_dir=out_dir)
        )
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out_dir),
            duration=end - start,
            output=out_dir,
            inputs=[src],
            name="Frame Extractor",
        )

    def _scenes(
        self, src: str, info: ff.MediaInfo, folder: str, base: str, ext: str, q: list[str]
    ) -> None:
        threshold = float(self.scene_var.get())
        min_len = common.number(
            self.min_scene_var.get() or "0", t("frame_extractor.min_scene"), 0, 3600
        )
        out_dir = fresh_folder(folder, f"{base} scenes")
        dur = info.duration
        job = fe.SceneFrames(
            src=src,
            threshold=threshold,
            min_len=min_len,
            fps=self._fps(),
            duration=dur,
            pattern=os.path.join(out_dir, base).replace("%", "%%") + f"_scene_%04d.{ext}",
            quality=tuple(q),
        )
        self.log_line(
            t(
                "frame_extractor.finding_scenes_sensitivity_threshold_2f_out_dir",
                threshold=threshold,
                out_dir=out_dir,
            )
        )
        common.queue_job(
            self,
            common.Job(
                name="Scene frames", out=out_dir, work=job.run, duration=dur * 1.3, inputs=[src]
            ),
        )

    def _sheet(
        self, src: str, info: ff.MediaInfo, folder: str, base: str, ext: str, _q: list[str]
    ) -> None:
        """A contact sheet (the Contact Sheet tool's engine, its default look)."""
        layout = cs.Layout(
            cols=int(common.number(self.cols_var.get(), t("frame_extractor.columns"), 1, 12)),
            rows=int(common.number(self.rows_var.get(), t("frame_extractor.rows"), 1, 20)),
            tile_width=int(
                common.number(self.tile_w_var.get(), t("frame_extractor.thumb_width"), 64, 1920)
            ),
        )
        corner = cs.Corner.BOTTOM_RIGHT if self.stamp_var.get() else cs.Corner.OFF
        out = unique_path(os.path.join(folder, f"{base}_contact_sheet.{ext}"))
        job = cs.SheetJob(
            info=info,
            layout=layout,
            labels=cs.Labels(timestamps=corner),
            picking=cs.Picking(),
            threshold=None,
            cuts=None,
            quality=int(self.quality_var.get()),
        )
        self.log_line(
            t(
                "frame_extractor.contact_sheet_cols_rows_out",
                cols=layout.cols,
                rows=layout.rows,
                out=out,
            )
        )
        common.queue_job(
            self, common.Job(name="Contact sheet", out=out, work=job.run, inputs=[src])
        )
