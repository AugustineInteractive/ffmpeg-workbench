"""gui/pages/visuals/pip.py - Picture-in-Picture

Put one video inside another: size as a share of the background's width
(the inset keeps its own shape), any corner or a custom spot, border,
rounded corners, opacity, and a time window - the inset starts playing when
it appears, can fade or slide in and out, and the background's length and
sound are kept (or the inset's sound, or both mixed).  The inset can move
with keyframes.
"""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal

from core import ffmpeg as ff
from core import filters as fl
from core import keyframes as kf
from core import ui
from core.i18n import Labels, t, t_or
from core.ops import pip as pip_ops
from core.ops.shared import RenderJob
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.keyframes import KeyframePanel
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.time_fields import Span
from gui.kit.var import DoubleVar, StringVar
from gui.kit.widgets import ColourBox

POSITIONS = Labels(
    "pip.positions",
    {
        "tl": "Top left",
        "tc": "Top centre",
        "tr": "Top right",
        "ml": "Middle left",
        "c": "Centre",
        "mr": "Middle right",
        "bl": "Bottom left",
        "bc": "Bottom centre",
        "br": "Bottom right",
        "custom": "Custom (%)",
    },
)
PIP_SHAPES = Labels("pip.shapes", {"rect": "Rectangle", "circle": "Circle / oval"})
ANIMS = Labels(
    "pip.anims",
    {
        "none": "Just appear",
        "fade": "Fade in and out",
        "left": "Slide in from the left",
        "right": "Slide in from the right",
        "top": "Slide in from the top",
        "bottom": "Slide in from the bottom",
    },
)
AUDIO = Labels(
    "pip.audio",
    {"bg": "Background's sound", "fg": "Inset's sound", "mix": "Both mixed", "none": "No sound"},
)
#: how the inset mixes with the background (the Effects Lab's blends, core/ops/fxlab.BLENDS)
BLEND_LABELS = Labels(
    "fxlab.blends",
    {
        "normal": "Normal",
        "screen": "Screen (lighter)",
        "multiply": "Multiply (darker)",
        "overlay": "Overlay",
        "softlight": "Soft light",
        "hardlight": "Hard light",
        "difference": "Difference",
        "lighten": "Lighten",
        "darken": "Darken",
        "addition": "Add",
    },
)


class PIPPage(Page):
    TOOL = ToolId.PICTURE_IN_PICTURE

    placeChanged = Signal()

    # i / o: the inset shows from / until the frame shown
    def mark_in(self) -> None:
        self.window.start.use_here()

    def mark_out(self) -> None:
        self.window.end.use_here()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._bg: ff.MediaInfo | None = None
        self._fg: ff.MediaInfo | None = None
        self._job: str | None = None
        self.bg_row = FileBox(self.src_var, on_change=self._bg_changed)
        self.src_row = self.bg_row
        self.fg_row = FileBox(on_change=self._fg_changed)
        self.compare = Compare()
        self._make_inset()
        self._make_timing()
        self.motion = KeyframePanel(
            here=lambda: self.compare.position, start=self._start_key, on_change=self._changed
        )
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.bg_row.path, "pip"))
        self.main_action = self._render

    def _make_inset(self) -> None:
        """Where the inset sits, how big, and how it looks."""
        self.size_var = DoubleVar(30)
        self.margin_var = DoubleVar(3)
        self.opacity_var = DoubleVar(1.0)
        self.place_var = StringVar(POSITIONS["br"])
        self.cx_var, self.cy_var = StringVar("50"), StringVar("50")
        self.border_var = StringVar("0")
        self.colour_btn = ColourBox("#FFFFFF", on_change=lambda _c: self._changed())
        self.radius_var = StringVar("0")
        self.shape_var = StringVar(PIP_SHAPES["rect"])
        self.feather_var = StringVar("0")
        self.blend_var = StringVar(BLEND_LABELS["normal"])
        # how much of the inset's own edges to cut off, in % of its size
        self.crop_vars: list[StringVar] = [StringVar("0") for _ in range(4)]
        for var in (
            self.size_var,
            self.margin_var,
            self.opacity_var,
            self.cx_var,
            self.cy_var,
            self.border_var,
            self.radius_var,
            self.shape_var,
            self.feather_var,
            self.blend_var,
            *self.crop_vars,
        ):
            var.trace_add("write", lambda *_: self._changed())
        self.place_var.trace_add("write", lambda *_: self._placed())

    def _make_timing(self) -> None:
        """When the inset shows, how it comes and goes, and the sound."""
        self.window = Span(
            joiner=t_or("pip.until", "until"),
            end_hint=t_or("hint.empty_until_the_inset_ends", "(empty = until the inset ends)"),
            here=lambda: self.compare.position,
            source=lambda: self.bg_row.path,
            on_change=self._changed,
        )
        self.anim_var = StringVar(ANIMS["none"])
        self.anim_dur_var = StringVar("0.5")
        self.audio_var = StringVar(AUDIO["bg"])
        for var in (self.anim_var, self.anim_dur_var):
            var.trace_add("write", lambda *_: self._changed())

    # what the QML shows ────────────────────────────────────────────────────
    def _g_lists(self) -> dict[str, list[str]]:
        return {
            "positions": list(POSITIONS.values()),
            "shapes": list(PIP_SHAPES.values()),
            "anims": list(ANIMS.values()),
            "audio": list(AUDIO.values()),
            "blends": list(BLEND_LABELS.values()),
            "crops": [t(f"pip.crop_{side}") for side in ("left", "top", "right", "bottom")],
        }

    def _g_custom(self) -> bool:
        return self._place() == "custom"

    def _g_crops(self) -> list[QObject]:
        return list(self.crop_vars)

    lists = Property("QVariantMap", _g_lists, constant=True)  # type: ignore[assignment]
    cropVars = Property("QVariantList", _g_crops, constant=True)  # type: ignore[assignment]
    customPlace = Property(bool, _g_custom, notify=placeChanged)  # type: ignore[assignment]

    def _place(self) -> str:
        return next((k for k, v in POSITIONS.items() if v == self.place_var.get()), "br")

    def _placed(self) -> None:
        self.placeChanged.emit()
        self._changed()

    # ────────────────────────────────────────────────────────────────────────
    def _bg_changed(self, path: str) -> None:
        self._bg = ff.try_probe(path)
        self.compare.load(path)
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "pip"))
        self._changed()

    def _fg_changed(self, path: str) -> None:
        self._fg = ff.try_probe(path)
        self._changed()

    def _crop(self) -> tuple[float, float, float, float]:
        """The crop typed: % from the left, top, right and bottom (each 0-45)."""
        left, top, right, bottom = (
            common.number(v.get() or "0", t("pip.crop"), 0, 45) for v in self.crop_vars
        )
        return left, top, right, bottom

    def _start_key(self) -> kf.Key:
        """The first keyframe: where the inset sits now."""
        try:
            spec = self.spec(still=True)
        except ValueError:
            return kf.Key(0.0)
        x, y = spec.centre()
        return kf.Key(spec.start, x, y, 100.0, 0.0, spec.opacity)

    def _numbers(self) -> dict[str, float]:
        """The numbers typed in the inset's boxes (ValueError naming a wrong one)."""
        return {
            "cx": common.number(self.cx_var.get() or "50", "X %", 0, 100),
            "cy": common.number(self.cy_var.get() or "50", "Y %", 0, 100),
            "border": common.number(
                self.border_var.get() or "0", t("contact_sheet.border"), 0, 100
            ),
            "radius": common.number(self.radius_var.get() or "0", t("pip.corners"), 0, 500),
            "anim_dur": common.number(
                self.anim_dur_var.get() or "0.5", t("pip.animation_length"), 0.05, 10
            ),
            "feather": common.number(
                self.feather_var.get() or "0", t_or("pip.soft", "Soft edge"), 0, 100
            ),
        }

    def spec(self, still: bool = False) -> pip_ops.PipSpec:
        if self._bg is None or not self._bg.has_video or self._fg is None or not self._fg.has_video:
            raise ValueError("Choose a background video and an inset video.")
        start, end = self.window.span()
        if end is None and self._fg.duration:
            end = min(start + self._fg.duration, self._bg.duration or start + self._fg.duration)
        n = self._numbers()
        return pip_ops.PipSpec(
            bg_size=common.even_size(self._bg),
            fg_size=common.even_size(self._fg),
            pct=float(self.size_var.get()),
            place=self._place(),
            custom=(n["cx"], n["cy"]),
            margin_pct=float(self.margin_var.get()),
            border=int(n["border"]),
            border_colour=self.colour_btn.rgb,
            radius=int(n["radius"]),
            opacity=float(self.opacity_var.get()),
            start=start,
            end=end,
            anim=next((k for k, v in ANIMS.items() if v == self.anim_var.get()), "none"),
            anim_dur=n["anim_dur"],
            shape=PIP_SHAPES.code_of(self.shape_var.get(), "rect"),
            feather=n["feather"],
            blend=BLEND_LABELS.code_of(self.blend_var.get(), "normal"),
            keys=() if still or not self.motion.active else tuple(self.motion.key_list),
            ease=self.motion.ease,
            crop=self._crop(),
        )

    def _changed(self, *_a: object) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(300, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        try:
            spec = self.spec()
        except ValueError:
            return
        fg = fl.preview_movie(self.fg_row.path)
        g = pip_ops.pip_graph(spec, "[in]", fg, "")
        self.compare.set_filter(g, keep_time=True)

    def _render(self) -> None:
        src, fg = self.bg_row.path, self.fg_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        fginfo = common.check_source(self, fg, what="Inset video")
        if fginfo is None:
            return
        self._bg, self._fg = info, fginfo
        try:
            spec = self.spec()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = common.output_for(self, self.out_row, src, "pip", inputs=[fg])
        if not out:
            return
        mode = next((k for k, v in AUDIO.items() if v == self.audio_var.get()), "bg")
        dur = info.duration
        sound, audio = pip_ops.pip_audio(
            mode, spec.start, dur, fg_audio=fginfo.has_audio, bg_audio=info.has_audio
        )
        graph = pip_ops.pip_graph(spec) + sound
        common.render(
            self,
            RenderJob(
                src=src,
                info=info,
                out=out,
                graph=graph,
                extra_files=[fg],
                name="Picture-in-Picture",
                audio=audio,
                limit=dur,
                duration=dur,
                inputs=[fg],
            ),
            encoder=self.encoder,
        )
