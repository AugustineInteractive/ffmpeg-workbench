"""gui/pages/visuals/deinterlace.py - Deinterlace

Turn interlaced video (TV, camcorder, DVD) into clean progressive frames:

* Smart - finds the frames that are actually interlaced (idet) and fixes
  only those; progressive frames pass through untouched.  Recommended.
* Every frame - deinterlace everything (for files with wrong flags).
* Double rate - one frame per field: 25i -> 50p / 29.97i -> 59.94p, the
  smoothest motion, like the original broadcast.
* Undo telecine - film transferred to 29.97 fps (3:2 pulldown) back to its
  original 23.976 progressive frames.

The field order is read from the file; it can be forced when the file lies.
"""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import tasks, ui
from core.i18n import Labels, t
from core.ops.deinterlace import SCAN_FRAMES, FieldScan, deinterlace_chain, scan_fields
from core.ops.shared import RenderJob
from core.tools import ToolId
from gui.kit import common
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import StringVar

MODES = Labels(
    "deinterlace.modes",
    {
        "smart": "Smart - only frames that are interlaced (recommended)",
        "all": "Every frame",
        "double": "Double frame rate (smoothest motion)",
        "ivtc": "Undo telecine (film at 29.97 → 23.976)",
    },
)
ENGINES = Labels(
    "deinterlace.engines",
    {
        "bwdif": "BWDIF (best)",
        "yadif": "YADIF (classic)",
        "w3fdif": "W3FDIF (BBC)",
        "estdif": "ESTDIF (edge-directed)",
    },
)
ORDERS = Labels(
    "deinterlace.orders",
    {"auto": "From the file", "tff": "Top field first", "bff": "Bottom field first"},
)
#: what the file says its fields are, in words
FIELD_ORDERS = {
    "progressive": "progressive",
    "tt": "interlaced, top field first",
    "bb": "interlaced, bottom field first",
    "tb": "interlaced (top coded first)",
    "bt": "interlaced (bottom coded first)",
}


class DeinterlacePage(Page):
    TOOL = ToolId.DEINTERLACE

    textsChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self._job: str | None = None
        self._info_text = ""
        self._check_text = ""
        self._checking = False
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.compare = Compare()
        self.mode_var = StringVar(MODES["smart"])
        self.engine_var = StringVar(ENGINES["bwdif"])
        self.order_var = StringVar(ORDERS["auto"])
        for var in (self.mode_var, self.engine_var, self.order_var):
            var.trace_add("write", lambda *_: self._changed())
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "prores"))
        self.out_row = SaveBox(
            suggest=lambda: self.suggest_output(self.src_row.path, "progressive")
        )
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_lists(self) -> dict[str, list[str]]:
        return {
            "modes": list(MODES.values()),
            "engines": list(ENGINES.values()),
            "orders": list(ORDERS.values()),
        }

    def _g_info(self) -> str:
        return self._info_text

    def _g_check(self) -> str:
        return self._check_text

    def _g_checking(self) -> bool:
        return self._checking

    lists = Property("QVariantMap", _g_lists, constant=True)  # type: ignore[assignment]
    infoText = Property(str, _g_info, notify=textsChanged)  # type: ignore[assignment]
    checkText = Property(str, _g_check, notify=textsChanged)  # type: ignore[assignment]
    checking = Property(bool, _g_checking, notify=textsChanged)  # type: ignore[assignment]

    def _say(self, *, info: str | None = None, check: str | None = None) -> None:
        if info is not None:
            self._info_text = info
        if check is not None:
            self._check_text = check
        self.textsChanged.emit()

    # ────────────────────────────────────────────────────────────────────────
    def _keys(self) -> tuple[str, str, str]:
        mode = next((k for k, v in MODES.items() if v == self.mode_var.get()), "smart")
        engine = next((k for k, v in ENGINES.items() if v == self.engine_var.get()), "bwdif")
        order = next((k for k, v in ORDERS.items() if v == self.order_var.get()), "auto")
        return mode, engine, order

    def _chain(self) -> str:
        return deinterlace_chain(*self._keys())

    def _source_changed(self, path: str) -> None:
        self._info = info = ff.try_probe(path)
        if info is not None and info.has_video:
            v = info.require_video()
            fo = v.field_order or "unknown"
            self._say(
                info=t(
                    "deinterlace.width_height_fps_3f_fps_the_file",
                    width=v.width,
                    height=v.height,
                    fps=v.fps,
                    label=FIELD_ORDERS.get(fo, fo),
                )
            )
        self._say(check="")
        self.compare.load(path)
        self._changed()
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "progressive"))

    # ── Checking the video ────────────────────────────────────────────
    @Slot()
    def check_fields(self) -> None:
        """Watch a stretch of the video for interlaced frames, then set the
        mode and field order to suit what was seen."""
        info, path = self._info, self.src_row.path
        if info is None or not info.has_video:
            self._say(check=t("deinterlace.check_first"))
            return
        self._checking = True
        self._say(check=t("deinterlace.checking", n=SCAN_FRAMES))
        tasks.submit(
            partial(scan_fields, path, info.duration),
            on_done=partial(self._checked, path),
            on_error=self._check_failed,
            name="FieldScan",
        )

    def _checked(self, path: str, scan: FieldScan) -> None:
        self._checking = False
        self.textsChanged.emit()
        if path != self.src_row.path:
            return  # another video was chosen meanwhile
        advice = scan.advice()
        if advice is not None:
            mode, order = advice
            self.mode_var.set(MODES[mode])
            self.order_var.set(ORDERS[order])
            self._changed()
        key = scan.verdict + (f"_{scan.order}" if scan.verdict == "interlaced" else "")
        self._say(check=t(f"deinterlace.scan.{key}", n=scan.looked_at))

    def _check_failed(self, exc: BaseException) -> None:
        self._checking = False
        self._say(check=t("deinterlace.check_failed", error=str(exc)))

    def _show_filter(self) -> None:
        self._job = None
        self.compare.set_filter(self._chain())

    def _changed(self) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(250, self._show_filter)

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        out = common.output_for(self, self.out_row, src, "progressive")
        if not out:
            return
        self.log(self._chain())
        common.render(
            self,
            RenderJob(src=src, info=info, out=out, chain=self._chain(), name="Deinterlace"),
            encoder=self.encoder,
        )
