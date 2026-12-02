"""
tabs/visuals/beauty.py - Beauty & Skin: faces found and followed through a
video and retouched (core/ops/beauty.py) - smoother skin that keeps its
texture, an even tone, brighter eyes and teeth, a soft glow.
"""

from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING

from core.i18n import Choices, t_or
from core.queue_manager import TaskContext
from core.scaling import px
from tabs.kit.vision_page import VisionPage

if TYPE_CHECKING:  # needs the Vision pack: imported once it's ready
    from core.ops.beauty import Look
    from core.vision.frames import Output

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


class BeautyTab(VisionPage):
    TITLE = ("tab.beauty", "Beauty & Skin")
    BLURB = (
        "toolinfo.beauty",
        "Smoother skin that keeps its texture, an even tone, brighter eyes and teeth - "
        "on faces only, found and followed automatically.",
    )
    ICON = "💄"
    AFTER = ("beauty.after", "Retouched")
    RENDER = ("beauty.render", "💄  RETOUCH VIDEO")
    SUFFIX = "retouched"
    TOOL = "Beauty & Skin"

    def build_settings(self, body: tk.Misc) -> None:
        box = tk.LabelFrame(
            body, text=f" {t_or('beauty.retouch', 'Retouch')} ", padx=px(12), pady=px(8)
        )
        box.pack(fill="x", padx=px(20), pady=px(4))
        self.vars = {
            k: tk.DoubleVar(value=v)
            for k, v in zip(
                ("smooth", "tone", "eyes", "teeth", "glow"), PRESETS["Natural"], strict=True
            )
        }
        labels = {
            "smooth": t_or("beauty.smooth", "Smooth skin:"),
            "tone": t_or("beauty.tone", "Even the tone:"),
            "eyes": t_or("beauty.eyes", "Brighten eyes:"),
            "teeth": t_or("beauty.teeth", "Whiten teeth:"),
            "glow": t_or("beauty.glow", "Soft glow:"),
        }
        for row, (key, var) in enumerate(self.vars.items()):
            scale = tk.Scale(
                box, variable=var, from_=0, to=1, resolution=0.05, orient="horizontal",
                length=px(240), command=lambda _v: self.changed(),
            )  # fmt: skip
            self.form_row(box, row, labels[key], scale)
        presets = tk.Frame(box)
        presets.grid(row=len(self.vars), column=0, columnspan=3, sticky="w", pady=px(4))
        for name in PRESETS:
            tk.Button(
                presets, text=name, relief="flat", command=lambda n=name: self._preset(n)
            ).pack(side="left", padx=px(2))

    def _preset(self, name: str) -> None:
        for var, value in zip(self.vars.values(), PRESETS[name], strict=True):
            var.set(value)
        self.changed()

    def settings(self) -> Look:
        from core.ops.beauty import Look

        return Look(**{k: float(v.get()) for k, v in self.vars.items()})

    def preview_frame(self, path: str, at: float, max_side: int, chosen: Look) -> object:
        from core.ops import beauty

        return beauty.preview(path, at, chosen, max_side=max_side)

    def work(self, src: str, part: str, how: Output, ctx: TaskContext, chosen: Look) -> None:
        from core.ops import beauty

        ctx.log(t_or("beauty.working", "Finding faces and retouching every frame…"))
        beauty.run(src, part, chosen, how, progress=ctx.progress, cancelled=ctx.cancelled)
