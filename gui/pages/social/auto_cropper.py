"""gui/pages/social/auto_cropper.py - Auto-Cropper

Remove black bars (letterboxing / pillarboxing) automatically.  Several
points across the video are sampled with FFmpeg's cropdetect (threshold
relative to the bit depth, so 10-bit HDR works too); the largest picture
area seen is kept so bright scenes never get over-cropped.  Before/after
preview (the bars that go shaded), then render.
"""

from __future__ import annotations

from functools import partial
from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import tasks
from core.i18n import t
from core.ops.auto_cropper import detect_bars, trim_edges
from core.ops.crop import crop_chain
from core.ops.shared import RenderJob
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import StringVar


class AutoCropperPage(Page):
    TOOL = ToolId.AUTO_CROPPER
    stateChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self.box: tuple[int, int, int, int] | None = None  # the picture inside the bars: x, y, w, h
        self._result = ""
        self._detecting = False
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.compare = Compare()
        self.edge_var = StringVar("0")
        self.edge_var.trace_add("write", lambda *_: self._show_box())
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "nobars"))
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_result(self) -> str:
        return self._result

    def _g_detecting(self) -> bool:
        return self._detecting

    def _g_keep(self) -> dict[str, Any]:
        """What stays, in the video's pixels ({} when nothing is cropped)."""
        try:
            keep = self.final_box()
        except ValueError:
            keep = None
        if keep is None or self._info is None or not self._info.has_video:
            return {}
        vw, vh = self._info.require_video().display_size
        x, y, w, h = keep
        return {"x": x, "y": y, "w": w, "h": h, "vw": vw, "vh": vh}

    result = Property(str, _g_result, notify=stateChanged)  # type: ignore[assignment]
    detecting = Property(bool, _g_detecting, notify=stateChanged)  # type: ignore[assignment]
    keep = Property("QVariantMap", _g_keep, notify=stateChanged)  # type: ignore[assignment]

    # ────────────────────────────────────────────────────────────────────────
    def final_box(self) -> tuple[int, int, int, int] | None:
        """What is kept: the picture found, less the edge trim (None: nothing to
        crop).  ValueError when the edge box isn't a number or leaves too little."""
        if self._info is None or not self._info.has_video:
            return self.box
        w, h = self._info.require_video().display_size
        margin = int(common.number(self.edge_var.get(), t("auto_cropper.trim_edges"), 0, 4000))
        try:
            return trim_edges(self.box, margin, w, h)
        except ValueError:
            raise ValueError(t("auto_cropper.trim_edges_too_much")) from None

    def _show_box(self) -> None:
        """Preview and outline what will be kept."""
        self.stateChanged.emit()
        try:
            box = self.final_box()
        except ValueError:
            return
        self.compare.set_filter(crop_chain(*box) if box else "")

    def _say(self, text: str, detecting: bool = False) -> None:
        self._result, self._detecting = text, detecting
        self.stateChanged.emit()

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        self.box = None
        self.compare.load(path)
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "nobars"))
        self.detect()

    @Slot()
    def detect(self) -> None:
        path, info = self.src_row.path, self._info
        if not path or info is None or not info.has_video:
            return
        self._say(t("auto_cropper.looking_for_black_bars"), True)

        def done(box: tuple[int, int, int, int] | None) -> None:
            if path != self.src_row.path:
                return
            w, h = info.require_video().display_size
            if not box or (box[2] >= w - 2 and box[3] >= h - 2):
                self.box = None
                self._say(t("auto_cropper.no_black_bars_found_nothing_to_crop"))
            else:
                self.box = box
                x, y, bw, bh = box
                self._say(
                    t("auto_cropper.picture_is_bw_bh_at_x_y", bw=bw, bh=bh, x=x, y=y, w=w, h=h)
                )
            self._show_box()

        tasks.submit(
            partial(detect_bars, path, info.duration),
            on_done=done,
            on_error=lambda _e: done(None),
            name="AutoCrop",
        )

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        try:
            box = self.final_box()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        if not box:
            dialogs.showinfo(
                t("common.warning"), t("auto_cropper.no_black_bars_were_found_in_this")
            )
            return
        out = common.output_for(self, self.out_row, src, "nobars")
        if not out:
            return
        x, y, w, h = box
        common.render(
            self,
            RenderJob(
                src=src, info=info, out=out, chain=crop_chain(x, y, w, h), name="Auto-Cropper"
            ),
            encoder=self.encoder,
        )
