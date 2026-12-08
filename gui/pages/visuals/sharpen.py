"""gui/pages/visuals/sharpen.py - Sharpen

Bring back detail, with a before/after view:

* Smart sharpen (CAS) - AMD's contrast-adaptive sharpening: sharpens soft areas
  more than already-sharp edges, so it rarely halos.  Recommended.
* Unsharp mask - the classic, with radius and amount.
* Clarity - large-radius local contrast ("pop") without sharpening noise.
"""

from __future__ import annotations

from PySide6.QtCore import Property, Slot

from core.i18n import Choices, Labels, t_or
from core.ops.shared import RenderJob
from core.ops.sharpen import edges_only, sharpen_chain
from core.tools import ToolId
from gui.kit import common
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, DoubleVar, IntVar, StringVar

METHODS = Labels(
    "sharpen.methods",
    {
        "cas": "Smart sharpen (CAS) - recommended",
        "unsharp": "Unsharp mask (classic)",
        "clarity": "Clarity (local contrast)",
    },
)
PRESETS = Choices(
    "sharpen.presets", {"Subtle": 0.25, "Light": 0.45, "Medium": 0.65, "Strong": 0.85}
)


class SharpenPage(Page):
    TOOL = ToolId.SHARPEN

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.compare = Compare()
        self.method_var = StringVar(METHODS["cas"])
        self.amount_var = DoubleVar(PRESETS["Light"])
        self.radius_var = IntVar(5)
        self.edges_var = BooleanVar(False)
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "sharp"))
        self._job = ""
        for var in (self.method_var, self.amount_var, self.radius_var, self.edges_var):
            var.trace_add("write", lambda *_: self._changed())
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_methods(self) -> list[str]:
        return list(METHODS.values())

    def _g_presets(self) -> list[dict[str, object]]:
        return [{"text": name, "value": value} for name, value in PRESETS.items()]

    methodChoices = Property("QVariantList", _g_methods, constant=True)  # type: ignore[assignment]
    presets = Property("QVariantList", _g_presets, constant=True)  # type: ignore[assignment]

    @Slot(result=bool)
    def unsharp(self) -> bool:
        return self._method() == "unsharp"

    # ────────────────────────────────────────────────────────────────────────
    def _method(self) -> str:
        return next((k for k, v in METHODS.items() if v == self.method_var.get()), "cas")

    def _chain(self) -> str:
        chain = sharpen_chain(
            self._method(), float(self.amount_var.get()), int(self.radius_var.get())
        )
        return edges_only(chain, self.edges_var.get())

    def _source_changed(self, path: str) -> None:
        self.compare.load(path)
        self._changed()
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "sharp"))

    def _show_filter(self) -> None:
        self._job = ""
        self.compare.set_filter(self._chain())

    def _changed(self) -> None:
        if self._job:
            from core import ui

            ui.after_cancel(self._job)
        self._job = self.after(250, self._show_filter)

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        out = common.output_for(self, self.out_row, src, "sharp")
        if not out:
            return
        common.render(
            self,
            RenderJob(
                src=src,
                info=info,
                out=out,
                chain=self._chain(),
                name=t_or("sharpen.sharpen_3", "Sharpen"),
            ),
            encoder=self.encoder,
        )
