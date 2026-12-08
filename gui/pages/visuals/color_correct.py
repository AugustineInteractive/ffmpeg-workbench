"""gui/pages/visuals/color_correct.py - Colour Corrector

Exposure, contrast, tone (blacks / shadows / highlights / whites), white
balance, saturation, vibrance, hue and sharpening, with a live in-app
before/after preview of the exact filter chain that will be rendered.
"""

from __future__ import annotations

from typing import ClassVar

from PySide6.QtCore import Property, Slot

from core import ui
from core.i18n import Choices, Labels, t, t_or
from core.ops import color_correct as cc
from core.ops.shared import RenderJob
from core.tools import ToolId
from gui.kit import common
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.kit.widgets import ChoiceBox

#: the sliders' names, translated (core/ops/color_correct.py keeps the English)
CONTROL_NAMES = Labels(
    "color_correct.control",
    {
        "exposure": "Exposure (stops)",
        "contrast": "Contrast",
        "brightness": "Brightness",
        "gamma": "Gamma (midtones)",
        "blacks": "Blacks",
        "shadows": "Shadows",
        "highlights": "Highlights",
        "whites": "Whites",
        "temperature": "Temperature (cool / warm)",
        "tint": "Tint (green / magenta)",
        "saturation": "Saturation",
        "vibrance": "Vibrance",
        "hue": "Hue rotate (degrees)",
        "sharpen": "Sharpen",
    },
)

#: (title key, English, icon, the sliders in it)
GROUPS = [
    ("color_correct.light", "Light", "sun", ("exposure", "contrast", "brightness", "gamma")),
    (
        "color_correct.colour",
        "Colour",
        "palette",
        ("temperature", "tint", "saturation", "vibrance", "hue"),
    ),
    ("color_correct.tone", "Tone", "contrast", ("blacks", "shadows", "highlights", "whites")),
    ("color_correct.detail", "Detail", "focus", ("sharpen",)),
]

#: the looks, shown in the current language
LOOKS = Choices("color_correct.looks", cc.LOOKS)

AUTO_LEVELS = Labels(
    "color_correct.auto_levels",
    {
        cc.AutoLevels.OFF: "Off",
        cc.AutoLevels.CONTRAST: "Auto levels (contrast only)",
        cc.AutoLevels.COLOUR: "Auto levels and colour",
    },
)


class ColourCorrectorPage(Page):
    TOOL = ToolId.BASIC_COLOUR_CORRECTOR
    #: the sliders were tab.vars[...] in 1.4 (``vars`` is the page's own map now)
    RECIPE_KEYS: ClassVar[dict[str, str]] = {f"sliders[{k}]": f"vars[{k}]" for k in cc.CONTROLS}

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._preview_job: str | None = None
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.compare = Compare()
        self.look_var = StringVar(LOOKS.label("Neutral (reset)"))
        self.auto_levels = ChoiceBox(
            AUTO_LEVELS, cc.AutoLevels.OFF, on_change=lambda _v: self._schedule_preview()
        )
        self.auto_wb_var = BooleanVar(False)
        self.auto_wb_var.trace_add("write", lambda *_: self._schedule_preview())
        self.sliders: dict[str, DoubleVar] = {}
        for key, control in cc.CONTROLS.items():
            var = DoubleVar(control.default)
            var.trace_add("write", lambda *_: self._schedule_preview())
            self.sliders[key] = var
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores", "dnxhr"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "graded"))
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_sliders(self) -> dict[str, object]:
        return dict(self.sliders)

    def _g_groups(self) -> list[dict[str, object]]:
        out: list[dict[str, object]] = []
        for key, english, icon, keys in GROUPS:
            controls = [
                {
                    "key": k,
                    "label": CONTROL_NAMES.get(k, cc.CONTROLS[k].label),
                    "lo": cc.CONTROLS[k].lo,
                    "hi": cc.CONTROLS[k].hi,
                    "step": cc.CONTROLS[k].step,
                    "neutral": cc.CONTROLS[k].default,
                }
                for k in keys
            ]
            out.append({"title": t_or(key, english), "icon": icon, "controls": controls})
        return out

    def _g_looks(self) -> list[str]:
        return list(LOOKS)

    sliderVars = Property("QVariantMap", _g_sliders, constant=True)  # type: ignore[assignment]
    groups = Property("QVariantList", _g_groups, constant=True)  # type: ignore[assignment]
    lookChoices = Property("QVariantList", _g_looks, constant=True)  # type: ignore[assignment]

    @Slot(str)
    def applyLook(self, name: str) -> None:
        """A quick look chosen: every slider set as it says."""
        self._apply_look(name)

    @Slot()
    def resetAll(self) -> None:
        self.auto_levels.value = cc.AutoLevels.OFF
        self.auto_wb_var.set(False)
        self.look_var.set(LOOKS.label("Neutral (reset)"))
        self._apply_look(LOOKS.label("Neutral (reset)"))

    # ── behaviour ───────────────────────────────────────────────────────────
    def chain(self) -> str:
        """The chain the preview shows and the render uses."""
        return cc.full_chain(self.values(), self.auto_levels.value, self.auto_wb_var.get())

    def values(self) -> dict[str, float]:
        return {k: float(v.get()) for k, v in self.sliders.items()}

    def _apply_look(self, name: str) -> None:
        merged = dict(cc.DEFAULTS)
        merged.update(LOOKS.get(name) or {})
        for key, var in self.sliders.items():
            var.set(merged[key])
        self._schedule_preview()

    def _source_changed(self, path: str) -> None:
        self.compare.load(path)
        self.compare.set_filter(self.chain())
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "graded"))

    def _schedule_preview(self) -> None:
        if self._preview_job is not None:
            ui.after_cancel(self._preview_job)
        self._preview_job = self.after(150, self._update_preview)

    def _update_preview(self) -> None:
        self._preview_job = None
        self.compare.set_filter(self.chain())

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        chain = self.chain()
        if not chain:
            self.log_line(t("color_correct.no_adjustments_set_the_video_will_just"))
        out = common.output_for(self, self.out_row, src, "graded")
        if not out:
            return
        common.render(
            self,
            RenderJob(src=src, info=info, out=out, chain=chain, name="Colour Correct"),
            encoder=self.encoder,
        )
