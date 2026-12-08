"""gui/pages/social/contact_sheet/page.py - Contact Sheet: a grid of frames from a
video, with its details on top.

Open a video and a classic contact sheet appears straight away (4 x 5 frames,
the file's details, each frame's time).  From there:

* the grid: preset sizes or any columns x rows, tile width, gaps, margin,
  borders, background;
* the frames: "Previous set" / "Next set" show other moments (each set lands
  between the ones before, never repeating one), evenly spread or at shot
  changes, leaving out the start and end (titles, credits) if wanted;
* the text: which details the header shows (or a title of your own), where
  the times go, tile numbers, font, size and colour;
* the picture: PNG, JPEG or WebP.

The preview is the real sheet, made small; saving makes the same sheet at full
size with the same frames.  The work is core/ops/contact_sheet.py.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import replace
from enum import StrEnum
from functools import partial

from PySide6.QtCore import Property, QUrl, Signal, Slot

from core import ffmpeg as ff
from core import filekinds, tasks, ui
from core.errors import Cancelled
from core.i18n import Labels, t
from core.ops import contact_sheet as cs
from core.paths import temp_dir
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, StringVar
from gui.kit.widgets import ChoiceBox, ColourBox
from gui.pages.social.contact_sheet.text import TextBox
from gui.pages.social.contact_sheet.work import PreviewJob, smaller

GRIDS = ((3, 3), (4, 4), (4, 5), (5, 6), (6, 8), (8, 10))
SAMPLING = Labels(
    "contact_sheet.sampling",
    {cs.Sampling.EVEN: "Evenly through the video", cs.Sampling.SCENES: "At shot changes"},
)


class Picture(StrEnum):
    PNG = "png"
    JPG = "jpg"
    WEBP = "webp"


PICTURES = Labels(
    "contact_sheet.pictures",
    {
        Picture.PNG: "PNG (sharpest)",
        Picture.JPG: "JPEG (smaller)",
        Picture.WEBP: "WebP (smallest)",
    },
)


class Sensitivity(StrEnum):
    FEWER = "fewer"
    NORMAL = "normal"
    MORE = "more"


SENSITIVITY = Labels(
    "contact_sheet.sensitivity",
    {
        Sensitivity.FEWER: "Clear cuts only",
        Sensitivity.NORMAL: "Normal",
        Sensitivity.MORE: "Subtle cuts too",
    },
)
THRESHOLDS = {Sensitivity.FEWER: 0.45, Sensitivity.NORMAL: 0.3, Sensitivity.MORE: 0.18}


class ContactSheetPage(Page):
    TOOL = ToolId.CONTACT_SHEET
    accepted_kinds = ("video",)
    stateChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._info: ff.MediaInfo | None = None
        self._variant = 0
        self._cuts: dict[tuple[str, float], list[float]] = {}  # (file, threshold) -> shot changes
        self._gen = 0  # bumps on every preview request: older results are dropped
        self._after: str | None = None
        self._folder: str | None = None  # the previews (made on first use)
        self.sheet_path = ""  # the preview on show
        self._status = t("contact_sheet.open_a_video_to_see_its_contact")
        self._bad = False
        self.src_row = FileBox(kind="video", on_change=self._load)
        self._make_grid()
        self._make_frames()
        self.text = TextBox(self._changed)
        self.out_row = SaveBox(kind="image", ext=".png", suggest=self._suggest)
        self.picture = ChoiceBox(PICTURES, Picture.PNG, on_change=self._picture_changed)
        self.quality_var = StringVar("92")
        self.main_action = self._render

    def _make_grid(self) -> None:
        self.cols_var, self.rows_var = StringVar("4"), StringVar("5")
        self.tile_var, self.gap_var = StringVar("384"), StringVar("8")
        self.margin_var, self.border_var = StringVar("20"), StringVar("0")
        for var in (
            self.cols_var,
            self.rows_var,
            self.tile_var,
            self.gap_var,
            self.margin_var,
            self.border_var,
        ):
            var.trace_add("write", self._changed)
        self.bg_btn = ColourBox("#141414", on_change=self._recolour)
        self.border_btn = ColourBox("#FFFFFF", on_change=self._recolour)

    def _make_frames(self) -> None:
        self.sampling = ChoiceBox(SAMPLING, cs.Sampling.EVEN, on_change=self._sampling_changed)
        self.sensitivity = ChoiceBox(SENSITIVITY, Sensitivity.NORMAL, on_change=self._changed)
        self.skip_start_var, self.skip_end_var = StringVar("0"), StringVar("0")
        self.skip_dark_var = BooleanVar(False)
        for var in (self.skip_start_var, self.skip_end_var, self.skip_dark_var):
            var.trace_add("write", self._changed)

    # what the QML shows ────────────────────────────────────────────────────
    def _g_status(self) -> str:
        return self._status

    def _g_bad(self) -> bool:
        return self._bad

    def _g_set(self) -> int:
        return self._variant + 1

    def _g_sheet(self) -> str:
        return QUrl.fromLocalFile(self.sheet_path).toString() if self.sheet_path else ""

    def _g_scenes(self) -> bool:
        return self.sampling.value is cs.Sampling.SCENES

    def _g_grids(self) -> list[dict[str, int]]:
        return [{"cols": c, "rows": r} for c, r in GRIDS]

    status = Property(str, _g_status, notify=stateChanged)  # type: ignore[assignment]
    statusBad = Property(bool, _g_bad, notify=stateChanged)  # type: ignore[assignment]
    setNumber = Property(int, _g_set, notify=stateChanged)  # type: ignore[assignment]
    sheet = Property(str, _g_sheet, notify=stateChanged)  # type: ignore[assignment]
    scenes = Property(bool, _g_scenes, notify=stateChanged)  # type: ignore[assignment]
    grids = Property("QVariantList", _g_grids, constant=True)  # type: ignore[assignment]

    def _say(self, text: str, bad: bool = False) -> None:
        self._status, self._bad = text, bad
        self.stateChanged.emit()

    # ── Settings ──────────────────────────────────────────────────────────
    @Slot(int, int)
    def grid(self, cols: int, rows: int) -> None:
        self.cols_var.set(str(cols))
        self.rows_var.set(str(rows))

    def _recolour(self, _colour: str) -> None:
        self._changed()

    def _sampling_changed(self, *_: object) -> None:
        self._changed()

    def _picture_changed(self, picture: Picture) -> None:
        path = self.out_row.path
        if path:
            self.out_row.set(os.path.splitext(path)[0] + "." + picture.value)

    def _settings(self) -> tuple[cs.Layout, cs.Labels, cs.Picking]:
        """The sheet as set on the page.  ValueError (a sentence) when a box is wrong."""
        layout = cs.Layout(
            cols=int(common.number(self.cols_var.get(), t("frame_extractor.columns"), 1, 12)),
            rows=int(common.number(self.rows_var.get(), t("frame_extractor.rows"), 1, 20)),
            tile_width=int(
                common.number(self.tile_var.get(), t("contact_sheet.tile_width_2"), 64, 1920)
            ),
            gap=int(common.number(self.gap_var.get(), "Gap", 0, 200)),
            margin=int(common.number(self.margin_var.get(), t("contact_sheet.margin"), 0, 400)),
            border=int(common.number(self.border_var.get(), t("contact_sheet.border"), 0, 40)),
            background=self.bg_btn.colour,
            border_colour=self.border_btn.colour,
        )
        labels = self.text.labels()
        picking = cs.Picking(
            sampling=self.sampling.value,
            skip_start=common.number(
                self.skip_start_var.get() or "0", t("contact_sheet.skip_start_2"), 0, 45
            ),
            skip_end=common.number(
                self.skip_end_var.get() or "0", t("contact_sheet.skip_end_2"), 0, 45
            ),
            variant=self._variant,
            skip_dark=self.skip_dark_var.get(),
        )
        return layout, labels, picking

    # ── The preview ───────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        """A dropped video becomes the source."""
        if filekinds.kind_of(path) != "video":
            return False
        self.src_row.set(path)
        self.src_row.flush()
        return True

    def _load(self, path: str) -> None:
        self._info = ff.try_probe(path) if path else None
        self._variant = 0
        if self._info is not None and not self._info.has_video:
            self._info = None
            self._say(t("contact_sheet.that_file_has_no_picture_choose_a"), True)
        self._changed()

    @Slot(int)
    def step(self, by: int) -> None:
        self._variant = max(0, self._variant + by)
        self._changed()

    @Slot()
    def first_set(self) -> None:
        self._variant = 0
        self._changed()

    def _changed(self, *_: object) -> None:
        """Any setting changed: make a new preview once the typing stops."""
        self.stateChanged.emit()
        if self._after is not None:
            ui.after_cancel(self._after)
        self._after = self.after(350, self._preview)

    def _preview(self) -> None:
        self._after = None
        info = self._info
        if info is None:
            return
        try:
            layout, labels, picking = self._settings()
        except ValueError as exc:
            self._say(str(exc), True)
            return
        self._gen += 1
        self._folder = self._folder or temp_dir("sheet_preview_")
        small, k = smaller(info, layout)
        full = cs.plan(info, layout, labels, picking).geo
        if labels.text_size:
            labels = replace(labels, text_size=max(6, round(labels.text_size * k)))
        job = PreviewJob(
            sheet=cs.Plan(info.path, (), cs.geometry(info, small, 0), small, labels, ()),
            info=info,
            picking=picking,
            threshold=self._threshold(),
            cuts=self._cuts,
            folder=self._folder,
            gen=self._gen,
            stale=self._stale,
        )
        self._say(t("contact_sheet.making_the_preview"))
        tasks.submit(
            job.make,
            on_done=partial(self._preview_ready, job.gen, layout.count, full),
            on_error=partial(self._preview_failed, job.gen),
            name="ContactSheetPreview",
            pool="preview",
        )

    def _stale(self, gen: int) -> bool:
        return gen != self._gen

    def _threshold(self) -> float | None:
        if self.sampling.value is not cs.Sampling.SCENES:
            return None
        return THRESHOLDS[self.sensitivity.value]

    def _preview_ready(self, gen: int, frames: int, full: cs.Geometry, path: str) -> None:
        if gen != self._gen:
            return
        self.sheet_path = path
        self._say(
            t(
                "contact_sheet.frames_frames_saved_at_width_height_px",
                frames=frames,
                width=full.width,
                height=full.height,
            )
        )

    def _preview_failed(self, gen: int, exc: BaseException) -> None:
        if gen != self._gen or isinstance(exc, Cancelled):
            return
        self._say(t("contact_sheet.no_preview_exc", exc=exc), True)

    # ── Saving ────────────────────────────────────────────────────────────
    def _suggest(self) -> str:
        src = self.src_row.path
        return (
            self.suggest_output(src, "contact_sheet", "." + self.picture.value.value) if src else ""
        )

    def _output(self, src: str) -> str | None:
        ext = "." + self.picture.value.value
        out = self.out_row.path or self.suggest_output(src, "contact_sheet", ext)
        if os.path.splitext(out)[1].lower().replace("jpeg", "jpg") != ext:
            out = os.path.splitext(out)[0] + ext
        out = self.confirm_output(out, [src], default_ext=ext)
        if out:
            self.out_row.set(out)
        return out

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        try:
            layout, labels, picking = self._settings()
            quality = int(
                common.number(self.quality_var.get() or "92", t("youtube.quality"), 1, 100)
            )
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = self._output(src)
        if not out:
            return
        threshold = self._threshold()
        job = cs.SheetJob(
            info=info,
            layout=layout,
            labels=labels,
            picking=picking,
            threshold=threshold,
            cuts=self._cuts.get((src, threshold)) if threshold is not None else None,
            quality=quality,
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
            self,
            common.Job(name="Contact Sheet", out=out, work=job.run, duration=None, inputs=[src]),
        )

    def on_app_closing(self) -> None:
        if self._folder:
            shutil.rmtree(self._folder, ignore_errors=True)
            self._folder = None  # a new one is made if the page is used again
