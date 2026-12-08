"""gui/pages/visuals/beauty.py - Beauty & Skin

Faces found and followed through a video and retouched (core/ops/beauty.py):
smoother skin that keeps as much of its texture as you like, an even tone,
brighter eyes and teeth, lips tinted a colour you choose, a soft glow.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from PySide6.QtCore import Property, Slot

from core.i18n import Choices, t, t_or
from core.queue_manager import TaskContext
from core.tools import ToolId
from gui.kit.var import DoubleVar
from gui.kit.vision_page import VisionPage
from gui.kit.widgets import ColourBox

if TYPE_CHECKING:  # needs the Vision pack: imported once it's ready
    from core.ops.beauty import Look
    from core.vision.frames import Output

#: what a preset sets, in this order
PRESET_KEYS = ("smooth", "tone", "eyes", "teeth", "glow")
#: preset -> (smooth, tone, eyes, teeth, glow)
PRESETS = Choices(
    "beauty.presets",
    {
        "Natural": (0.4, 0.25, 0.2, 0.2, 0.0),
        "Soft": (0.6, 0.4, 0.3, 0.3, 0.15),
        "Glam": (0.85, 0.6, 0.5, 0.5, 0.3),
        "Off": (0.0, 0.0, 0.0, 0.0, 0.0),
    },
)
AMOUNTS = ("smooth", "tone", "eyes", "teeth", "glow", "texture", "lips")


class BeautyPage(VisionPage):
    TOOL = ToolId.BEAUTY
    SUFFIX = "retouched"
    NAME = "Beauty & Skin"
    #: 1.4 kept the amounts as ``vars[...]``; ``vars`` is every page's Var map now
    RECIPE_KEYS: ClassVar[dict[str, str]] = {f"amounts[{k}]": f"vars[{k}]" for k in AMOUNTS}

    def build_settings(self) -> None:
        self.amounts: dict[str, DoubleVar] = {
            k: DoubleVar(v) for k, v in zip(PRESET_KEYS, PRESETS["Natural"], strict=True)
        }
        self.amounts["texture"] = DoubleVar(0.55)
        self.amounts["lips"] = DoubleVar(0.0)
        self.lip_colour = ColourBox("#b8325a", on_change=lambda _c: self.changed())
        for var in self.amounts.values():
            var.trace_add("write", lambda *_: self.changed())

    # what the QML shows ────────────────────────────────────────────────────
    def _g_sliders(self) -> list[dict[str, object]]:
        labels = {
            "smooth": t_or("beauty.smooth", "Smooth skin:"),
            "tone": t_or("beauty.tone", "Even the tone:"),
            "eyes": t_or("beauty.eyes", "Brighten eyes:"),
            "teeth": t_or("beauty.teeth", "Whiten teeth:"),
            "glow": t_or("beauty.glow", "Soft glow:"),
            "texture": t("beauty.texture"),
            "lips": t("beauty.lips"),
        }
        from gui.bridge import tidy

        return [{"key": k, "label": tidy(labels[k]), "var": self.amounts[k]} for k in AMOUNTS]

    def _g_presets(self) -> list[str]:
        return list(PRESETS)

    sliders = Property("QVariantList", _g_sliders, constant=True)  # type: ignore[assignment]
    presets = Property("QVariantList", _g_presets, constant=True)  # type: ignore[assignment]

    @Slot(str)
    def preset(self, name: str) -> None:
        self._preset(name)

    # ────────────────────────────────────────────────────────────────────────
    def _preset(self, name: str) -> None:
        values = PRESETS[name]
        for key, value in zip(PRESET_KEYS, values, strict=True):
            self.amounts[key].set(value)
        if not any(values):  # "Off" turns the lip colour off too
            self.amounts["lips"].set(0.0)
        self.changed()

    def settings(self) -> Look:
        from core.ops.beauty import Look

        amounts = {k: float(v.get()) for k, v in self.amounts.items()}
        return Look(**amounts, lip_colour=self.lip_colour.colour)

    def preview_frame(self, path: str, at: float, max_side: int, chosen: Look) -> object:
        from core.ops import beauty

        return beauty.preview(path, at, chosen, max_side=max_side)

    def work(self, src: str, part: str, how: Output, ctx: TaskContext, chosen: Look) -> None:
        from core.ops import beauty

        ctx.log(t_or("beauty.working", "Finding faces and retouching every frame…"))
        beauty.run(src, part, chosen, how, progress=ctx.progress, cancelled=ctx.cancelled)
