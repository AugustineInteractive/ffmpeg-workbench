"""gui/pages/social/watermark.py - Watermarker (text)

Burn a text watermark: any corner, centre or a custom spot (clicked or dragged
on the picture), rotated if you like, or moving - bouncing around like the DVD
logo, hopping to a new place every few seconds, or along keyframes.  Show it
all the time or only at chosen times, with soft fades.  Rendered by libass
(core/ass.py), so any text works and sizes scale with the video.
"""

from __future__ import annotations

import os
import shutil
from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from core import ass, ui
from core import ffmpeg as ff
from core import keyframes as kf
from core.i18n import Labels, t, t_or
from core.ops.shared import RenderJob
from core.ops.text_watermark import PLACES, TextMark, build_script, centre_of, parse_ranges
from core.paths import temp_dir
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.keyframes import KeyframePanel
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, DoubleVar, IntVar, StringVar
from gui.kit.widgets import ColourBox

#: where the text can go, shown in the current language
PLACE_LABELS = Labels("watermark.places", PLACES)


class WatermarkPage(Page):
    TOOL = ToolId.WATERMARKER
    sourceChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self._job: str | None = None
        self._pdir: str | None = None
        self._pn = 0
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.compare = Compare()
        self._make_text()
        self._make_place()
        self.motion = KeyframePanel(
            here=lambda: self.compare.position, start=self._start_key, on_change=self._changed
        )
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.out_row = SaveBox(
            suggest=lambda: self.suggest_output(self.src_row.path, "watermarked")
        )
        self.main_action = self._render

    def _make_text(self) -> None:
        self.text_var = StringVar(t_or("watermark.sample.my_channel", "© My Channel"))
        self.font_var = StringVar("Montserrat")
        self.size_var = IntVar(48)
        self.opacity_var = DoubleVar(0.8)
        self.bold_var, self.italic_var = BooleanVar(True), BooleanVar(False)
        self.shadow_var, self.outline_var = BooleanVar(True), BooleanVar(True)
        self.col_btn = ColourBox("#FFFFFF", on_change=lambda _c: self._changed())

    def _make_place(self) -> None:
        self.place_var = StringVar(PLACE_LABELS["br"])
        self.angle_var = StringVar("0")
        self.cx_var, self.cy_var = StringVar("50"), StringVar("50")
        self.every_var, self.rand_var = StringVar("3"), BooleanVar(False)
        self.always_var = BooleanVar(True)
        self.ranges_var = StringVar("0-5, 20-25")
        self.fade_var = BooleanVar(True)
        self._place_was = self.place_var.get()
        self.place_var.trace_add("write", lambda *_: self._place_picked())
        for var in (
            self.text_var,
            self.font_var,
            self.size_var,
            self.opacity_var,
            self.bold_var,
            self.italic_var,
            self.shadow_var,
            self.outline_var,
            self.angle_var,
            self.cx_var,
            self.cy_var,
            self.every_var,
            self.rand_var,
            self.always_var,
            self.ranges_var,
            self.fade_var,
        ):
            var.trace_add("write", lambda *_: self._changed())

    # what the QML shows ────────────────────────────────────────────────────
    def _g_places(self) -> list[str]:
        return list(PLACE_LABELS.values())

    def _g_fonts(self) -> list[str]:
        return ass.families()

    def _g_video(self) -> dict[str, Any]:
        if self._info is None or not self._info.has_video:
            return {"w": 0, "h": 0}
        w, h = self._info.require_video().display_size
        return {"w": w, "h": h}

    placeChoices = Property("QVariantList", _g_places, constant=True)  # type: ignore[assignment]
    fontChoices = Property("QVariantList", _g_fonts, constant=True)  # type: ignore[assignment]
    video = Property("QVariantMap", _g_video, notify=sourceChanged)  # type: ignore[assignment]

    @Slot(result=str)
    def place(self) -> str:
        return PLACE_LABELS.code_of(self.place_var.get(), "br")

    @Slot(float, float)
    def placeAt(self, fx: float, fy: float) -> None:
        """A click or drag on the picture: the text's centre goes there (the chosen
        keyframe's place, when it moves by keyframes)."""
        x, y = round(fx * 100, 1), round(fy * 100, 1)
        if self.motion.active:
            self.motion.vars["x"].set(f"{x:g}")
            self.motion.vars["y"].set(f"{y:g}")
            self.motion.apply()
            return
        self.cx_var.set(f"{x:g}")
        self.cy_var.set(f"{y:g}")
        self.place_var.set(PLACE_LABELS["custom"])

    # ────────────────────────────────────────────────────────────────────────
    def _start_key(self) -> kf.Key:
        """The first keyframe: where the watermark sits now."""
        place = PLACE_LABELS.code_of(self.place_var.get(), "br")
        try:
            custom = (float(self.cx_var.get() or 50), float(self.cy_var.get() or 50))
        except ValueError:
            custom = (50.0, 50.0)
        x, y = centre_of(place, custom)
        try:
            angle = float(self.angle_var.get() or 0)
        except ValueError:
            angle = 0.0
        return kf.Key(0.0, x, y, 100.0, angle, float(self.opacity_var.get()))

    def script(self, w: int, h: int, duration: float) -> ass.Script:
        place = PLACE_LABELS.code_of(self.place_var.get(), "br")
        every = common.number(self.every_var.get() or "3", t("watermark.jump_every_2"), 0.2, 3600)
        mark = TextMark(
            text=self.text_var.get(),
            place=place,
            font=self.font_var.get(),
            size=int(self.size_var.get()),
            colour=self.col_btn.colour,
            opacity=float(self.opacity_var.get()),
            bold=self.bold_var.get(),
            italic=self.italic_var.get(),
            shadow=self.shadow_var.get(),
            outline=self.outline_var.get(),
            angle=common.number(self.angle_var.get() or "0", t("watermark.angle"), -360, 360),
            custom=(
                common.number(self.cx_var.get() or "50", "X %", 0, 100),
                common.number(self.cy_var.get() or "50", "Y %", 0, 100),
            ),
            every=every,
            random_every=(every, every * 2) if self.rand_var.get() else None,
            ranges=None if self.always_var.get() else parse_ranges(self.ranges_var.get()),
            fade=self.fade_var.get(),
            keys=tuple(self.motion.key_list) if self.motion.active else (),
            ease=self.motion.ease,
        )
        return build_script(mark, w, h, duration)

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        self.compare.load(path)
        self.sourceChanged.emit()
        self._changed()
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "watermarked"))

    def _place_picked(self) -> None:
        """A tiled mark is usually set at a slant (rising to the right): turn it when
        it is still level."""
        if self.place_var.get() == self._place_was:
            return
        self._place_was = self.place_var.get()
        tiled = PLACE_LABELS.code_of(self.place_var.get(), "br") == "tile"
        if tiled and self.angle_var.get().strip() in ("", "0"):
            self.angle_var.set("-30")
        self._changed()

    def _changed(self) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(250, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        info = self._info
        if info is None or not info.has_video or not self.text_var.get().strip():
            return
        try:
            w, h = common.even_size(info)
            sc = self.script(w, h, info.duration)
        except ValueError:
            return
        if self._pdir is None:
            self._pdir = temp_dir("wm_preview_")
        self._pn += 1
        path = sc.write(os.path.join(self._pdir, f"p{self._pn}.ass"))
        self.compare.set_filter(ass.subtitles_filter(path), keep_time=True)

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        if not self.text_var.get().strip():
            dialogs.showwarning(t("common.warning"), t("watermark.type_the_watermark_text"))
            return
        w, h = common.even_size(info)
        try:
            sc = self.script(w, h, info.duration)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = common.output_for(self, self.out_row, src, "watermarked")
        if not out:
            return
        work = temp_dir("wm_")
        path = sc.write(os.path.join(work, "watermark.ass"))

        def done(rc: int) -> None:
            shutil.rmtree(work, ignore_errors=True)
            self.show_result(rc, out)

        common.render(
            self,
            RenderJob(
                src=src, info=info, out=out, chain=ass.subtitles_filter(path), name="Watermarker"
            ),
            encoder=self.encoder,
            on_done=done,
        )

    def on_app_closing(self) -> None:
        if self._pdir:
            shutil.rmtree(self._pdir, ignore_errors=True)
            self._pdir = None  # a new one is made if the page is used again
