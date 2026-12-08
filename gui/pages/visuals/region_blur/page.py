"""gui/pages/visuals/region_blur/page.py - Privacy Blur

Hide faces, number plates, names or screens: drag rectangles (or ovals) on the
frame, choose blur, pixelate or a solid box for each, and when it applies (from
/ to).  A region can follow what it covers (motion tracking, with the Vision
pack).  Regions are stored relative to the frame, so they fit any resolution;
any number of regions of any kind can be combined.  The boxes on the preview
are editor.py's.
"""

from __future__ import annotations

import dataclasses
from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core.i18n import Choices, Labels, t, t_or
from core.ops.region_blur import KINDS, Region, Shape, blur_graph
from core.ops.shared import RenderJob
from core.queue_manager import TaskContext
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Job, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.time_fields import Span
from gui.kit.timeline import TimeRange
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.kit.vision_gate import with_vision
from gui.kit.widgets import ChoiceBox
from gui.pages.visuals.region_blur.editor import RegionEditor

PRESETS = Choices(
    "region_blur.presets",
    {  # name: (x, y, w, h) as fractions of the frame
        "Face (centre)": (0.38, 0.18, 0.24, 0.40),
        "Number plate (lower centre)": (0.40, 0.70, 0.20, 0.08),
        "Bottom strip (names, captions)": (0.0, 0.82, 1.0, 0.18),
        "Top-left corner": (0.0, 0.0, 0.25, 0.18),
        "Top-right corner": (0.75, 0.0, 0.25, 0.18),
        "Whole frame": (0.0, 0.0, 1.0, 1.0),
    },
)

#: how to hide a region, shown in the current language
KIND_LABELS = Labels("region_blur.kinds", KINDS)


def _add_preset_hint() -> str:
    return t_or("region_blur.add_a_preset_region", "Add a preset region…")


class RegionBlurPage(Page):
    TOOL = ToolId.PRIVACY_BLUR

    listChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self.regions: list[Region] = []
        self._sel: int | None = None
        self._job: str | None = None
        self._quiet = False  # the region's own values are being shown: not an edit
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.preview = Preview()
        self.pos_var = DoubleVar(0)
        self.scrub = TimeRange(
            on_change=lambda _s, _e, at: self.pos_var.set(at), show_handles=False
        )
        self.editor = RegionEditor(
            self.regions,
            at=lambda: float(self.pos_var.get()),
            size=self._shown_size,
            selected=self._selected,
            select=self._pick,
            add=self._add,
            moved=self._relist,
        )
        self.result_var = BooleanVar(False)
        self.preset_var = StringVar(_add_preset_hint())
        self._make_region_settings()
        self.follow_job = Job(self.cancel_render)
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "blurred"))
        self.pos_var.trace_add("write", lambda *_: self._moved_to())
        self.result_var.trace_add("write", lambda *_: self._refresh_preview())
        self.preset_var.trace_add("write", lambda *_: self._add_preset())
        self.main_action = self._render

    def _make_region_settings(self) -> None:
        """How the selected region (and the next one drawn) hides, and when."""
        self.kind_var = StringVar(KIND_LABELS["blur"])
        self.strength_var = DoubleVar(0.6)
        self.window = Span(
            end_hint=t_or("hint.empty_to_the_end", "(empty = to the end)"),
            here=lambda: float(self.pos_var.get()),
            source=lambda: self.src_row.path,
        )
        self.shape_box = ChoiceBox(
            {s: t(f"region_blur.shape_{s}") for s in Shape},
            Shape.RECT,
            on_change=lambda _s: self._edited(),
        )
        for var in (self.kind_var, self.strength_var):
            var.trace_add("write", lambda *_: self._edited())

    # ── what the QML shows ───────────────────────────────────────────────────
    def _g_lists(self) -> dict[str, list[str]]:
        return {"kinds": list(KIND_LABELS.values()), "presets": [_add_preset_hint(), *PRESETS]}

    def _g_rows(self) -> list[str]:
        return [f"{i + 1}. {r.label()}" for i, r in enumerate(self.regions)]

    def _g_chosen(self) -> int:
        return -1 if self._sel is None else self._sel

    def _g_tracked(self) -> bool:
        i = self._selected()
        return i is not None and bool(self.regions[i].track)

    lists = Property("QVariantMap", _g_lists, constant=True)  # type: ignore[assignment]
    rows = Property("QVariantList", _g_rows, notify=listChanged)  # type: ignore[assignment]
    chosen = Property(int, _g_chosen, notify=listChanged)  # type: ignore[assignment]
    tracked = Property(bool, _g_tracked, notify=listChanged)  # type: ignore[assignment]

    @Slot(int)
    def choose(self, index: int) -> None:
        if 0 <= index < len(self.regions):
            self._pick(index)

    @Slot()
    def remove(self) -> None:
        self._remove()

    @Slot()
    def apply_edit(self) -> None:
        self._apply_edit()

    # ── Source / preview ──────────────────────────────────────────────
    def _source_changed(self, path: str) -> None:
        self._info = info = ff.try_probe(path)
        dur = info.duration if info else 0.0
        self.scrub.set_duration(dur, info.fps if info else None)
        self.pos_var.set(0.0)
        self.preview.load(path, dur, 0.0)
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "blurred"))
        self._refresh_preview()

    def _moved_to(self) -> None:
        at = float(self.pos_var.get())
        self.scrub.set_playhead(at)
        self.preview.show(at)
        self.editor.draw()

    def _size(self) -> tuple[int, int]:
        return common.even_size(self._info) if self._info and self._info.has_video else (1920, 1080)

    def _shown_size(self) -> tuple[int, int]:
        """The picture's size as the preview shows it (its shape is what matters)."""
        info = self._info
        return info.require_video().display_size if info and info.has_video else (1920, 1080)

    def _refresh_preview(self) -> None:
        if self.result_var.get() and self.regions:
            w, h = self._size()
            self.preview.set_filter(blur_graph(self.regions, w, h, "[in]", ""), keep_time=True)
        else:
            self.preview.set_filter("", keep_time=False)
        self.editor.draw()

    # ── Motion tracking ───────────────────────────────────────────────
    @Slot()
    def follow(self) -> None:
        """Follow the selected region from the frame shown to its end."""
        i = self._selected()
        if i is None or not self.src_row.path:
            dialogs.showinfo(
                t("tab.privacy_blur"),
                t_or(
                    "region_blur.follow_how",
                    "Draw a box round the face, plate or screen on a frame where it is clearly "
                    "visible, keep it selected, then press Follow it.",
                ),
            )
            return
        with_vision(lambda: self._follow_ready(i))

    def _follow_ready(self, i: int) -> None:
        from core.vision import tracking

        src, r = self.src_row.path, self.regions[i]
        start = float(self.pos_var.get())
        box = r.at(start)
        end = r.end or 0.0
        path: list[list[float]] = []

        def work(ctx: TaskContext) -> None:
            ctx.log(t_or("region_blur.following", "Following it through the video…"))
            spots = tracking.follow(
                src, start, box, end=end, progress=ctx.progress, cancelled=ctx.cancelled
            )
            path.extend([s.t, s.x, s.y, s.w, s.h] for s in tracking.thin(spots))

        self.run_worker(
            work,
            on_done=lambda rc: self._followed(rc, i, start, path),
            btn=self.follow_job,
            inputs=[src],
            name="Privacy Blur",
        )

    def _followed(self, rc: int, i: int, start: float, path: list[list[float]]) -> None:
        if rc != 0 or not path or i >= len(self.regions):
            return
        r = self.regions[i]
        r.track = path
        r.start = min(r.start, start)
        self._relist(i)

    @Slot()
    def unfollow(self) -> None:
        i = self._selected()
        if i is not None and self.regions[i].track:
            r = self.regions[i]
            r.x, r.y, r.w, r.h = r.at(float(self.pos_var.get()))
            r.track = []
            self._relist(i)

    # ── Regions ───────────────────────────────────────────────────────
    def _selected(self) -> int | None:
        return self._sel if self._sel is not None and self._sel < len(self.regions) else None

    def _add(self, region: Region) -> None:
        region.kind = KIND_LABELS.code_of(self.kind_var.get(), "blur")
        region.strength = float(self.strength_var.get())
        region.shape = self.shape_box.value
        self.regions.append(region)
        self._relist(len(self.regions) - 1)

    def _add_preset(self) -> None:
        if self._quiet:
            return
        frac = PRESETS.get(self.preset_var.get())
        if frac:
            self._add(Region(*frac))
        self._quiet = True
        try:
            self.preset_var.set(_add_preset_hint())
        finally:
            self._quiet = False

    def _remove(self) -> None:
        i = self._selected()
        if i is not None:
            self.regions.pop(i)
            self._sel = None
            self._relist(min(i, len(self.regions) - 1))

    def _relist(self, select: int | None = None) -> None:
        if select is not None and select >= 0 and self.regions:
            self._sel = select
            self._select()
        elif not self.regions:
            self._sel = None
        self.listChanged.emit()
        self._refresh_preview()

    def _pick(self, index: int) -> None:
        """Region *index* chosen on the preview or in the list."""
        self._sel = index
        self._select()
        self.listChanged.emit()

    def _select(self) -> None:
        i = self._selected()
        if i is None:
            return
        r = self.regions[i]
        self._quiet = True
        try:
            self.kind_var.set(KIND_LABELS[r.kind])
            self.shape_box.value = next((s for s in Shape if s == r.shape), Shape.RECT)
            self.strength_var.set(r.strength)
            self.window.set(r.start, r.end)
        finally:
            self._quiet = False
        self.editor.draw()

    def _edited(self) -> None:
        """How the selected region hides changed: it changes at once."""
        i = self._selected()
        if self._quiet or i is None:
            return
        r = self.regions[i]
        r.kind = KIND_LABELS.code_of(self.kind_var.get(), "blur")
        r.shape = self.shape_box.value
        r.strength = float(self.strength_var.get())
        self.listChanged.emit()
        self._refresh_preview()

    # i / o (and the buttons): the selected region starts / stops at the frame shown
    @Slot()
    def mark_in(self) -> None:
        self.window.start.use_here()
        if self._selected() is not None:
            self._apply_edit()

    @Slot()
    def mark_out(self) -> None:
        self.window.end.use_here()
        if self._selected() is not None:
            self._apply_edit()

    def _apply_edit(self) -> None:
        i = self._selected()
        if i is None:
            return
        try:
            start, end = self.window.span()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        r = self.regions[i]
        r.kind = KIND_LABELS.code_of(self.kind_var.get(), "blur")
        r.shape = self.shape_box.value
        r.strength, r.start, r.end = float(self.strength_var.get()), start, end
        self._relist(i)

    # ── As a builder step (gui/builder) ───────────────────────────────
    def step_state(self) -> dict[str, object]:
        return {"regions": [dataclasses.asdict(r) for r in self.regions]}

    def set_step_state(self, state: dict[str, Any]) -> None:
        self.regions[:] = [Region(**r) for r in state.get("regions", [])]
        self._sel = None
        self._relist()

    # ── Render ────────────────────────────────────────────────────────
    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        if not self.regions:
            dialogs.showwarning(
                t("common.warning"), t("region_blur.add_at_least_one_region_drag_on")
            )
            return
        out = common.output_for(self, self.out_row, src, "blurred")
        if not out:
            return
        w, h = common.even_size(info)
        graph = blur_graph(self.regions, w, h)
        common.render(
            self,
            RenderJob(src=src, info=info, out=out, graph=graph, name="Privacy Blur"),
            encoder=self.encoder,
        )
