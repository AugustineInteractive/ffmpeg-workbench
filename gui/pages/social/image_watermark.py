"""gui/pages/social/image_watermark.py - Image Watermark

Put a logo (PNG with transparency, JPG, SVG-rendered PNG, or an animated
GIF/WebP) on a video: any corner or a custom spot (clicked or dragged on the
picture), sized as a percentage of the video's width, with opacity and an
optional time range with fades.  Animated logos keep looping for the whole video.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import filters as fl
from core import keyframes as kf
from core import ui
from core.i18n import Labels, t
from core.ops.image_watermark import POSITIONS, Logo, centre, logo_graph
from core.ops.shared import RenderJob, image_input_args
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.keyframes import KeyframePanel
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.time_fields import Span
from gui.kit.var import BooleanVar, DoubleVar, StringVar

#: how POSITIONS is shown (in the current language)
POSITION_LABELS = Labels("image_watermark.positions", {k: v.label for k, v in POSITIONS.items()})
CLEAR = {
    "": "image_watermark.clear_nothing",
    "white": "image_watermark.clear_white",
    "black": "image_watermark.clear_black",
}


class ImageWatermarkPage(Page):
    TOOL = ToolId.IMAGE_WATERMARK
    sourceChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self._job: str | None = None
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.logo_row = FileBox(kind="image", on_change=lambda _p: self._changed())
        self.compare = Compare()
        self.place_var = StringVar(POSITION_LABELS["br"])
        self.cx_var, self.cy_var = StringVar("50"), StringVar("50")
        self.size_var = DoubleVar(15)
        self.opacity_var = DoubleVar(0.85)
        self.margin_var = DoubleVar(3)
        self.window_var = BooleanVar(False)
        self.window = Span(
            start="0", end="10", here=lambda: self.compare.position, on_change=self._window_on
        )
        self.fade_var = StringVar("0.5")
        self.clear_var = StringVar("")
        self.motion = KeyframePanel(
            here=lambda: self.compare.position, start=self._start_key, on_change=self._changed
        )
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "logo"))
        for var in (
            self.place_var,
            self.cx_var,
            self.cy_var,
            self.size_var,
            self.opacity_var,
            self.margin_var,
            self.window_var,
            self.fade_var,
            self.clear_var,
        ):
            var.trace_add("write", lambda *_: self._changed())
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_places(self) -> list[str]:
        return list(POSITION_LABELS.values())

    def _g_clears(self) -> list[dict[str, str]]:
        return [{"value": k, "text": t(key)} for k, key in CLEAR.items()]

    def _g_video(self) -> dict[str, Any]:
        if self._info is None or not self._info.has_video:
            return {"w": 0, "h": 0}
        w, h = self._info.require_video().display_size
        return {"w": w, "h": h}

    placeChoices = Property("QVariantList", _g_places, constant=True)  # type: ignore[assignment]
    clearChoices = Property("QVariantList", _g_clears, constant=True)  # type: ignore[assignment]
    video = Property("QVariantMap", _g_video, notify=sourceChanged)  # type: ignore[assignment]

    @Slot(result=str)
    def place(self) -> str:
        return POSITION_LABELS.code_of(self.place_var.get(), "br")

    @Slot(float, float)
    def placeAt(self, fx: float, fy: float) -> None:
        """A click or drag on the picture: the logo's middle goes there (the chosen
        keyframe's place, when it moves by keyframes)."""
        if self.motion.active:
            self.motion.vars["x"].set(f"{round(fx * 100, 1):g}")
            self.motion.vars["y"].set(f"{round(fy * 100, 1):g}")
            self.motion.apply()
            return
        video = self._g_video()
        p = float(self.size_var.get()) / 100  # the logo's share of the width
        q = p * self._logo_aspect() * video["w"] / max(1, video["h"])  # ... of the height

        def spot(f: float, share: float) -> str:
            pct = (f - share / 2) / max(0.01, 1 - share) * 100
            return f"{round(min(100.0, max(0.0, pct)), 1):g}"

        self.cx_var.set(spot(fx, p))
        self.cy_var.set(spot(fy, q))
        self.place_var.set(POSITION_LABELS["custom"])

    # ────────────────────────────────────────────────────────────────────────
    def _logo_aspect(self) -> float:
        info = ff.try_probe(self.logo_row.path) if self.logo_row.path else None
        if info is None or not info.has_video:
            return 1.0
        lw, lh = info.require_video().display_size
        return lh / max(1, lw)

    def _start_key(self) -> kf.Key:
        """The first keyframe: where the logo sits now."""
        if self._info is None:
            return kf.Key(0.0, opacity=float(self.opacity_var.get()))
        w, h = common.even_size(self._info)
        x, y = centre(w, h, self._spec(None))
        return kf.Key(0.0, x, y, 100.0, 0.0, float(self.opacity_var.get()))

    def _spec(self, window: tuple[float, float] | None) -> Logo:
        return Logo(
            pct=float(self.size_var.get()),
            opacity=float(self.opacity_var.get()),
            place=POSITION_LABELS.code_of(self.place_var.get(), "br"),
            margin_pct=float(self.margin_var.get()),
            custom=(
                common.number(self.cx_var.get() or "50", "X %", 0, 100),
                common.number(self.cy_var.get() or "50", "Y %", 0, 100),
            ),
            window=window,
            fade=common.number(self.fade_var.get() or "0", t("muter.fade"), 0, 10),
            keys=tuple(self.motion.key_list) if self.motion.active else (),
            ease=self.motion.ease,
            aspect=self._logo_aspect(),
            clear=self.clear_var.get(),
        )

    def graph(self, info: ff.MediaInfo, logo_input: str = "[1:v]") -> str:
        w, h = common.even_size(info)
        window = None
        if self.window_var.get():
            a, b = self.window.span(info.duration)
            window = (a, b if b is not None else info.duration)
        return logo_graph(w, h, self._spec(window), logo_input)

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        self.compare.load(path)
        self.sourceChanged.emit()
        self._changed()
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "logo"))

    def _window_on(self) -> None:
        self.window_var.set(True)
        self._changed()

    # i / o: the logo shows from / to the frame shown
    def mark_in(self) -> None:
        self.window.start.use_here()

    def mark_out(self) -> None:
        self.window.end.use_here()

    def _changed(self) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(250, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        logo = self.logo_row.path
        if self._info is None or not logo:
            return
        try:
            g = self.graph(self._info, logo_input=fl.preview_movie(logo))
        except ValueError:
            return
        self.compare.set_filter(g.replace("[0:v]", "[in]").replace("[v]", ""), keep_time=True)

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        logo = self.logo_row.path
        linfo = common.check_source(self, logo, what=t("image_watermark.logo_image").rstrip(": "))
        if linfo is None:
            return
        try:
            graph = self.graph(info)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = common.output_for(self, self.out_row, src, "logo", inputs=[logo])
        if not out:
            return
        animated = (
            logo.lower().endswith((".gif", ".webp", ".apng"))
            and (linfo.require_video().nb_frames or 0) != 1
        )
        common.render(
            self,
            RenderJob(
                src=src,
                info=info,
                out=out,
                graph=graph,
                extra_inputs=image_input_args(logo, animated=animated),
                name="Image Watermark",
                inputs=[logo],
            ),
            encoder=self.encoder,
        )
