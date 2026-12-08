"""gui/pages/social/gif_maker.py - Pro GIF Maker

High-quality GIFs (or animated WebP) from any clip: a palette made for the
clip itself (palettegen/paletteuse in one pass), proper dithering choices,
frame rate, width, loop count and an optional size target - the GIF is
re-made smaller automatically until it fits.
"""

from __future__ import annotations

import os
from enum import StrEnum
from typing import TYPE_CHECKING

from PySide6.QtCore import Property, Slot

from core import ffmpeg as ff
from core.i18n import Labels, t
from core.ops.gif_maker import Animation, make_animation
from core.ops.shared import Steps
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.time_fields import Moment, seconds_text
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.kit.widgets import ChoiceBox

if TYPE_CHECKING:
    from core.queue_manager import TaskContext

DITHERS = Labels(
    "gif_maker.dithers",
    {
        "sierra2_4a": "Sierra (smooth, recommended)",
        "floyd_steinberg": "Floyd-Steinberg (detailed)",
        "bayer2": "Bayer pattern - fine",
        "bayer4": "Bayer pattern - coarse (smaller files)",
        "none": "None (posterised, smallest)",
    },
)


class AnimFormat(StrEnum):
    GIF = "gif"
    WEBP = "webp"


ANIM_FORMATS = Labels(
    "gif_maker.anim_formats", {AnimFormat.GIF: "GIF", AnimFormat.WEBP: "Animated WebP"}
)
FPS_CHOICES = ["8", "10", "12", "15", "20", "24", "30"]
WIDTH_CHOICES = ["240", "320", "400", "480", "640", "800"]
COLOUR_CHOICES = ["32", "64", "128", "256"]
LOOPS = {"forever": 0, "once": -1, "twice": 1, "3 times": 2}
SPEEDS = ["0.5×", "0.75×", "1×", "1.5×", "2×", "3×"]


class GifMakerPage(Page):
    TOOL = ToolId.PRO_GIF_MAKER

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.preview = Preview()
        self.pos_var = DoubleVar(0)
        self.pos_var.trace_add("write", lambda *_: self.preview.show(float(self.pos_var.get())))
        self.start = Moment("0", here=lambda: float(self.pos_var.get()))
        self.dur_var = StringVar("4")
        self.fps_var, self.width_var = StringVar("15"), StringVar("480")
        self.colours_var = StringVar("256")
        self.dither_var = StringVar(DITHERS["sierra2_4a"])
        self.loop_var = StringVar("forever")
        self.limit_var = StringVar("")
        self.format = ChoiceBox(ANIM_FORMATS, AnimFormat.GIF)
        self.speed_var = StringVar("1×")
        self.boomerang_var = BooleanVar(False)
        self.caption_var = StringVar()
        self.caption_top_var = BooleanVar(False)
        self.seamless_var = BooleanVar(False)
        self.out_row = SaveBox(kind="image", ext=".gif", suggest=self._suggest)
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_dithers(self) -> list[str]:
        return list(DITHERS.values())

    def _g_fixed(self) -> dict[str, list[str]]:
        return {
            "fps": FPS_CHOICES,
            "width": WIDTH_CHOICES,
            "colours": COLOUR_CHOICES,
            "loops": list(LOOPS),
            "speeds": SPEEDS,
        }

    ditherChoices = Property("QVariantList", _g_dithers, constant=True)  # type: ignore[assignment]
    lists = Property("QVariantMap", _g_fixed, constant=True)  # type: ignore[assignment]

    # i / o (and the buttons): the GIF starts / ends at the frame shown
    @Slot()
    def mark_in(self) -> None:
        self.start.use_here()

    @Slot()
    def mark_out(self) -> None:
        try:
            start = self.start.seconds(0.0) or 0.0
        except ValueError:
            start = 0.0
        length = float(self.pos_var.get()) - start
        if length > 0:
            self.dur_var.set(seconds_text(length))

    def _suggest(self) -> str:
        src = self.src_row.path
        ext = "." + self.format.value.value
        return self.suggest_output(src, "anim", ext) if src else ""

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        dur = self._info.duration if self._info else 0.0
        self.preview.load(path, dur, 0.0)
        self.pos_var.set(0.0)
        if not self.out_row.path:
            self.out_row.set(self._suggest())

    def _settings(self, info: ff.MediaInfo) -> tuple[float, float, float, int, float]:
        """start, length, frame rate, width, size limit (MB) - ValueError naming a field."""
        start = self.start.seconds(0.0, t("btn.start")) or 0.0
        dur = common.number(self.dur_var.get(), t("intro_maker.length"), 0.1, 600)
        fps = common.number(self.fps_var.get(), t("gif_maker.frame_rate_2"), 1, 60)
        width = int(common.number(self.width_var.get(), t("region_blur.width_col"), 16, 4096))
        limit = (
            common.number(self.limit_var.get(), t("gif_maker.max_size"), 0.05, 500)
            if self.limit_var.get().strip()
            else 0
        )
        if start >= info.duration:
            raise ValueError("The start time is past the end of the clip.")
        return start, dur, fps, width // 2 * 2, limit

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        try:
            start, dur, fps, width, limit = self._settings(info)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        dur = min(dur, info.duration - start)
        webp = self.format.value is AnimFormat.WEBP
        out = self.out_row.path or self._suggest()
        want = ".webp" if webp else ".gif"
        if not out.lower().endswith(want):
            out = os.path.splitext(out)[0] + want
        out = self.confirm_output(out, [src], default_ext=want)
        if not out:
            return
        self.out_row.set(out)
        look = Animation(
            fps,
            width,
            int(self.colours_var.get()),
            DITHERS.code_of(self.dither_var.get(), "sierra2_4a"),
            LOOPS.get(self.loop_var.get(), 0),
            int(limit * 1024 * 1024) if limit else 0,
            webp,
            speed=float((self.speed_var.get() or "1×").rstrip("×")),
            boomerang=self.boomerang_var.get(),
            caption=self.caption_var.get(),
            caption_top=self.caption_top_var.get(),
            seamless=self.seamless_var.get(),
        )

        def work(_p: object, _c: object, ctx: TaskContext) -> int:
            def runner(cmd: list[str], duration: float, lo: float, hi: float) -> None:
                ctx.span(lo, hi).run(cmd, duration=duration)

            return make_animation(
                src, ctx.output(), look, Steps(runner, ctx.log), start=start, dur=dur
            )

        common.queue_job(
            self, common.Job(name="GIF", out=out, work=work, duration=dur, inputs=[src])
        )
