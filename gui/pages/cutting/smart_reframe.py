"""gui/pages/cutting/smart_reframe.py - Smart Reframe

Turn landscape video into vertical / square (or any aspect) while the crop
window follows the action.

1. Analysis: FFmpeg reduces every frame to a small motion-energy map
   (frame differences at 8 fps); the centre of motion is tracked with a
   dead zone, smoothing and a gentle pull back to the centre, and snaps at
   scene cuts.
2. Render: the crop position is updated on every output frame (sendcmd),
   so the camera glides instead of jumping.

"Fit with blurred background" keeps the whole picture instead.  The window is
shown over the preview; with "Fixed - you choose where" it can be dragged.
"""

from __future__ import annotations

from typing import Any, NamedTuple

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core.i18n import Labels, t
from core.ops import reframe as rf
from core.ops.shared import RenderJob, frame_rate, keep_audio_args
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.boxes import BoxDrag
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.var import IntVar, StringVar


class Ratio(NamedTuple):
    """One row of RATIOS: how it's named, width:height, output size."""

    label: str
    ratio: tuple[int, int]
    size: tuple[int, int]


RATIOS = {
    "9:16": Ratio("9:16 - Shorts, Reels, TikTok", (9, 16), (1080, 1920)),
    "1:1": Ratio("1:1 - square", (1, 1), (1080, 1080)),
    "4:5": Ratio("4:5 - Instagram portrait", (4, 5), (1080, 1350)),
    "16:9": Ratio("16:9 - widescreen", (16, 9), (1920, 1080)),
    "4:3": Ratio("4:3 - classic", (4, 3), (1440, 1080)),
}
MODES = Labels(
    "smart_reframe.modes",
    {
        "follow": "Follow the action (responsive)",
        "smooth": "Smooth drift (calm, centred)",
        "centre": "Fixed centre (no tracking)",
        "fixed": "Fixed - you choose where",
        "fit": "Fit whole picture with blurred background",
    },
)

#: how RATIOS is shown (in the current language)
RATIO_LABELS = Labels("smart_reframe.ratios", {k: v.label for k, v in RATIOS.items()})


class SmartReframePage(Page):
    TOOL = ToolId.SMART_REFRAME
    windowChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self._info: ff.MediaInfo | None = None
        self._drag = BoxDrag()
        self.preview = Preview()
        self.ratio_var = StringVar(RATIO_LABELS["9:16"])
        self.mode_var = StringVar(MODES["follow"])
        self.ow_var, self.oh_var = StringVar("1080"), StringVar("1920")
        self.across_var, self.down_var = IntVar(50), IntVar(50)
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.out_row = SaveBox(suggest=self._suggest)
        self.ratio_var.trace_add("write", lambda *_: self._ratio_changed())
        for var in (self.mode_var, self.across_var, self.down_var):
            var.trace_add("write", lambda *_: self.windowChanged.emit())
        self.main_action = self._render

    def _suggest(self) -> str:
        return self.suggest_output(self.src_row.path, "reframed")

    # ── what the QML shows ──────────────────────────────────────────────────
    def _g_ratios(self) -> list[str]:
        return list(RATIO_LABELS.values())

    def _g_modes(self) -> list[str]:
        return list(MODES.values())

    def _g_fixed(self) -> bool:
        return self._mode() == "fixed"

    def _g_size(self) -> dict[str, int]:
        w, h = self._size()
        return {"w": w, "h": h}

    def _g_boxes(self) -> list[dict[str, Any]]:
        box = self._window_box()
        if box is None:
            return []
        x, y, w, h = box
        return [{"x": x, "y": y, "w": w, "h": h, "selected": self._mode() == "fixed"}]

    ratioChoices = Property("QVariantList", _g_ratios, constant=True)  # type: ignore[assignment]
    modeChoices = Property("QVariantList", _g_modes, constant=True)  # type: ignore[assignment]
    fixedPlace = Property(bool, _g_fixed, notify=windowChanged)  # type: ignore[assignment]
    video = Property("QVariantMap", _g_size, notify=windowChanged)  # type: ignore[assignment]
    boxes = Property("QVariantList", _g_boxes, notify=windowChanged)  # type: ignore[assignment]

    @Slot(float, float)
    def press(self, x: float, y: float) -> None:
        box = self._window_box()
        if box is None or self._mode() != "fixed":
            return
        w, h = self._size()
        if self._drag.begin(box, x, y, grab=0, bounds=(w, h)) != "move":
            self._drag.end()  # the window is moved, never resized

    @Slot(float, float)
    def dragTo(self, x: float, y: float) -> None:
        if self._drag.kind is None:
            return
        bx, by, bw, bh = self._drag.to(x, y)
        w, h = self._size()
        self.across_var.set(round(100 * bx / max(1, w - bw)) if w > bw else 50)
        self.down_var.set(round(100 * by / max(1, h - bh)) if h > bh else 50)

    @Slot()
    def release(self) -> None:
        self._drag.end()

    # ────────────────────────────────────────────────────────────────────────
    def _mode(self) -> str:
        return MODES.code_of(self.mode_var.get(), "follow")

    def _ratio_key(self) -> str:
        return RATIO_LABELS.code_of(self.ratio_var.get(), "9:16")

    def _ratio_changed(self) -> None:
        ow, oh = RATIOS[self._ratio_key()].size
        self.ow_var.set(str(ow))
        self.oh_var.set(str(oh))
        self.windowChanged.emit()

    def _size(self) -> tuple[int, int]:
        if self._info is None or not self._info.has_video:
            return 0, 0
        return common.even_size(self._info)

    def _window_box(self) -> tuple[float, float, float, float] | None:
        """Where the still window sits on the picture (video pixels), or None."""
        w, h = self._size()
        if not w or self._mode() == "fit":
            return None
        cw, ch = rf.crop_box(w, h, *RATIOS[self._ratio_key()].ratio)
        if self._mode() == "fixed":
            cx, cy = self._fixed_centre((w, h), (cw, ch))
        else:
            cx, cy = 0.5, 0.5
        return cx * w - cw / 2, cy * h - ch / 2, cw, ch

    def _fixed_centre(self, size: tuple[int, int], window: tuple[int, int]) -> rf.Point:
        across, down = float(self.across_var.get()) / 100, float(self.down_var.get()) / 100
        return rf.fixed_centre(across, down, size, window)

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        self.preview.load(path)
        self.windowChanged.emit()
        if not self.out_row.path:
            self.out_row.set(self._suggest())

    def _out_size(self) -> tuple[int, int]:
        ow = int(common.number(self.ow_var.get(), t("region_blur.width_col"), 16, 8192))
        oh = int(common.number(self.oh_var.get(), t("region_blur.height_col"), 16, 8192))
        return ow // 2 * 2, oh // 2 * 2

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        try:
            ow, oh = self._out_size()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = common.output_for(self, self.out_row, src, "reframed")
        if not out:
            return
        mode = self._mode()
        rw, rh = RATIOS[self._ratio_key()].ratio
        w, h = common.even_size(info)
        cw, ch = rf.crop_box(w, h, rw, rh)
        container = common.container_of(out)
        venc = self.encoder.video_encode(container)
        if mode == "fit":
            common.render(
                self,
                RenderJob(
                    src=src, info=info, out=out, chain=rf.fit_chain(ow, oh), name="Smart Reframe"
                ),
                encoder=venc,
            )
            return
        job = rf.ReframeJob(
            src=src,
            source=(w, h),
            window=(cw, ch),
            out_size=(ow, oh),
            fps=info.require_video().fps or 30.0,
            rate=frame_rate(info),
            duration=info.duration,
            tuning=None
            if mode in ("centre", "fixed")
            else rf.TUNING.get(mode, rf.TUNING["follow"]),
            venc=venc,
            audio=keep_audio_args(info, container),
            fixed=self._fixed_centre((w, h), (cw, ch)) if mode == "fixed" else None,
        )
        self.log_line(
            t("smart_reframe.reframing_w_h_cw_ch_window_ow", w=w, h=h, cw=cw, ch=ch, ow=ow, oh=oh)
        )
        common.queue_job(
            self,
            common.Job(
                name="Smart Reframe", out=out, work=job.run, duration=info.duration, inputs=[src]
            ),
        )
