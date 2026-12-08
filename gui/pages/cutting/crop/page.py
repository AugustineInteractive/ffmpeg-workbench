"""Manual Crop: the page

Drag a crop rectangle over the real picture (or type exact numbers), lock
it to a common aspect ratio, or let "Detect black bars" find letterboxing
automatically.  Optionally scale the result.  Sizes are always the size as
displayed, so rotated phone videos crop correctly.
"""

from __future__ import annotations

from typing import Any, NamedTuple

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import tasks
from core.i18n import t, t_or
from core.ops.auto_cropper import detect_bars
from core.ops.crop import crop_chain, fit_aspect
from core.ops.shared import RenderJob
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.boxes import BoxDrag
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.time_fields import fps_of
from gui.kit.timeline import TimeRange
from gui.kit.var import DoubleVar, IntVar, StringVar
from gui.pages.cutting.crop.pan import CropPan


class Aspect(NamedTuple):
    """One row of ASPECTS: id, how it's named, width:height (None: any)."""

    key: str
    label: str
    ratio: tuple[int, int] | None


ASPECTS = [
    Aspect("free", t_or("crop.free", "Free"), None),
    Aspect("16:9", "16:9 (YouTube)", (16, 9)),
    Aspect("9:16", "9:16 (Shorts / Reels)", (9, 16)),
    Aspect("1:1", "1:1 (square)", (1, 1)),
    Aspect("4:5", t_or("crop.4_5_instagram", "4:5 (Instagram)"), (4, 5)),
    Aspect("4:3", "4:3 (classic)", (4, 3)),
    Aspect("21:9", "21:9 (cinema)", (21, 9)),
]


class ManualCropPage(Page):
    TOOL = ToolId.MANUAL_CROP
    boxChanged = Signal()
    stateChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.vid_w, self.vid_h = 0, 0
        self.duration = 0.0
        self._info_text = ""
        self._detecting = False
        self._cx, self._cy, self._cw, self._ch = (IntVar(0) for _ in range(4))
        self._drag = BoxDrag()
        self.preview = Preview()
        self.timeline = TimeRange(on_change=self._moved, show_handles=False)
        self.pos_var = DoubleVar(0.0)
        self.aspect_var = StringVar("free")
        self.pan = CropPan(self._move_box)
        self.scale_var = StringVar("keep")
        self.sw_var, self.sh_var = StringVar("1080"), StringVar("1920")
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores"))
        self.out_row = SaveBox(suggest=self._suggest)
        self.aspect_var.trace_add("write", lambda *_: self._aspect_changed())
        for var in (self.pan.on_var, self.pan.which_var):
            var.trace_add("write", lambda *_: self.boxChanged.emit())
        self.main_action = self._render

    def _suggest(self) -> str:
        return self.suggest_output(self.src_row.path, "cropped")

    def transport(self) -> TimeRange:
        return self.timeline

    # ── what the QML shows ──────────────────────────────────────────────────
    def _g_aspects(self) -> list[dict[str, str]]:
        return [{"value": a.key, "text": a.label} for a in ASPECTS]

    def _g_boxes(self) -> list[dict[str, Any]]:
        if not self.vid_w:
            return []
        x, y, w, h = self.rect()
        boxes: list[dict[str, Any]] = []
        other = self.pan.other()
        if other is not None:
            ox, oy = self.pan.place(other)
            boxes.append(
                {
                    "x": ox,
                    "y": oy,
                    "w": w,
                    "h": h,
                    "selected": False,
                    "label": t(f"crop.pan_{other}"),
                }
            )
        boxes.append({"x": x, "y": y, "w": w, "h": h, "selected": True, "label": f"{w}×{h}"})
        return boxes

    def _g_crop(self) -> dict[str, int]:
        x, y, w, h = self.rect()
        return {"x": x, "y": y, "w": w, "h": h}

    def _g_size(self) -> dict[str, int]:
        return {"w": self.vid_w, "h": self.vid_h}

    def _g_info(self) -> str:
        return self._info_text

    def _g_detecting(self) -> bool:
        return self._detecting

    def _g_pan(self) -> dict[str, Any]:
        return {"on": self.pan.on_var, "which": self.pan.which_var}

    panVars = Property("QVariantMap", _g_pan, constant=True)  # type: ignore[assignment]
    aspects = Property("QVariantList", _g_aspects, constant=True)  # type: ignore[assignment]
    boxes = Property("QVariantList", _g_boxes, notify=boxChanged)  # type: ignore[assignment]
    crop = Property("QVariantMap", _g_crop, notify=boxChanged)  # type: ignore[assignment]
    video = Property("QVariantMap", _g_size, notify=stateChanged)  # type: ignore[assignment]
    infoText = Property(str, _g_info, notify=stateChanged)  # type: ignore[assignment]
    detecting = Property(bool, _g_detecting, notify=stateChanged)  # type: ignore[assignment]

    @Slot(float, float)
    def press(self, x: float, y: float) -> None:
        if not self.vid_w:
            return
        grab = max(8.0, self.vid_w / 80)
        self._drag.begin(
            self.rect(), x, y, grab=grab, bounds=(self.vid_w, self.vid_h), ratio=self._ratio()
        )

    @Slot(float, float)
    def dragTo(self, x: float, y: float) -> None:
        if self._drag.kind is not None:
            self.set_rect(*self._drag.to(x, y))

    @Slot()
    def release(self) -> None:
        self._drag.end()

    @Slot()
    def typed(self) -> None:
        self._clamp_and_draw()

    @Slot()
    def reset(self) -> None:
        self._reset()

    @Slot()
    def detectBars(self) -> None:
        self._detect_bars()

    # ── geometry ────────────────────────────────────────────────────────────
    def _ratio(self) -> tuple[int, int] | None:
        return next((r for k, _l, r in ASPECTS if k == self.aspect_var.get()), None)

    def rect(self) -> tuple[int, int, int, int]:
        return self._cx.get(), self._cy.get(), self._cw.get(), self._ch.get()

    def set_rect(self, x: float, y: float, w: float, h: float) -> None:
        # Round the edges, not the size, so dragging one edge never nudges the other
        wi = max(16, min(round(x + w) - round(x), self.vid_w))
        hi = max(16, min(round(y + h) - round(y), self.vid_h))
        xi = max(0, min(round(x), self.vid_w - wi))
        yi = max(0, min(round(y), self.vid_h - hi))
        for var, val in zip(
            (self._cx, self._cy, self._cw, self._ch), (xi, yi, wi, hi), strict=True
        ):
            var.set(val)
        self.pan.track(xi, yi)
        self.boxChanged.emit()

    def _move_box(self, x: int, y: int) -> None:
        self.set_rect(x, y, self._cw.get(), self._ch.get())

    def _clamp_and_draw(self) -> None:
        try:
            self.set_rect(*self.rect())
        except (TypeError, ValueError):
            self._reset()

    # ── actions ─────────────────────────────────────────────────────────────
    def _moved(self, _start: float, _end: float, pos: float) -> None:
        self.pos_var.set(pos)
        self.preview.show(pos)

    def _source_changed(self, path: str) -> None:
        info = ff.try_probe(path)
        if info is None or not info.has_video:
            self.vid_w = self.vid_h = 0
            self._info_text = t("webm_maker.not_a_readable_video")
            self.stateChanged.emit()
            self.boxChanged.emit()
            return
        v = info.require_video()
        self.vid_w, self.vid_h = v.display_size
        self.duration = info.duration
        rotated = t("crop.rotated_note", deg=v.rotation) if v.rotation else ""
        self._info_text = f"{ff.format_time(self.duration)}  ·  {self.vid_w}×{self.vid_h}{rotated}"
        self.stateChanged.emit()
        at = min(self.duration * 0.25, 30)
        self.timeline.set_duration(self.duration, fps_of(path))
        self.preview.load(path, self.duration, at)
        self.timeline.seek(at)
        self._reset()
        if not self.out_row.path:
            self.out_row.set(self._suggest())

    def _reset(self) -> None:
        self.aspect_var.set("free")
        self.pan.reset()
        if self.vid_w:
            self.set_rect(0, 0, self.vid_w, self.vid_h)

    def _aspect_changed(self) -> None:
        ratio = self._ratio()
        if ratio and self.vid_w:
            self.set_rect(*fit_aspect(self.vid_w, self.vid_h, *ratio))

    def _detect_bars(self) -> None:
        path = self.src_row.path
        if not path or not self.vid_w or self._detecting:
            return
        self._detecting = True
        self.stateChanged.emit()
        duration = self.duration

        def work() -> tuple[int, int, int, int] | None:
            return detect_bars(path, duration)

        tasks.submit(work, on_done=self._detected, on_error=self._not_detected, name="CropDetect")

    def _not_detected(self, _exc: BaseException) -> None:
        self._detected(None)

    def _detected(self, found: tuple[int, int, int, int] | None) -> None:
        self._detecting = False
        self.stateChanged.emit()
        if not found:
            dialogs.showinfo(t("common.warning"), t("crop.no_black_bars_found"))
            return
        self.aspect_var.set("free")
        self.set_rect(*found)
        self.log_line(
            t(
                "crop.black_bars_detected_picture_is_found_found2",
                found=found[2],
                found2=found[3],
                found3=found[0],
                found4=found[1],
            )
        )

    def _scale_to(self) -> tuple[int, int] | None:
        """The size to scale to (None: keep), ValueError naming a bad field."""
        if self.scale_var.get() != "scale":
            return None
        sw = int(common.number(self.sw_var.get(), t("region_blur.width_col"), 16, 8192))
        sh = int(common.number(self.sh_var.get(), t("region_blur.height_col"), 16, 8192))
        return sw // 2 * 2, sh // 2 * 2

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        x, y, w, h = self.rect()
        w, h = w // 2 * 2, h // 2 * 2
        try:
            scale_to = self._scale_to()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        (x, y), to = self.pan.path((x, y), (self.vid_w - w, self.vid_h - h))
        chain = crop_chain(x, y, w, h, scale_to, to=to, duration=info.duration)
        out = common.output_for(self, self.out_row, src, "cropped")
        if not out:
            return
        self.log_line(t("crop.cropping_to_w_h_at_x_y", w=w, h=h, x=x, y=y))
        common.render(
            self,
            RenderJob(src=src, info=info, out=out, chain=chain, name="Manual Crop"),
            encoder=self.encoder,
        )
