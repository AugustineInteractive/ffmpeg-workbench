"""gui/pages/visuals/lut.py - LUT Applicator

Apply a colour look-up table: 3D .cube/.3dl/.dat/.m3d/.csp files, 1D .cube
files, Hald CLUT images (.png/.tif), or one of the built-in looks.  An
intensity slider blends the look with the original, and the before/after
preview shows exactly what will be rendered.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Property, Slot

from core import ui
from core.i18n import Choices, t, t_or
from core.ops.lut import BUILTIN, INTERPOLATIONS, build_chain, builtin_lut_path
from core.ops.shared import RenderJob
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import DoubleVar, StringVar
from gui.kit.widgets import pick_other


def _custom() -> str:
    """The choice that means "the LUT file chosen below"."""
    return t_or("lut.use_a_file", "Use a LUT file…")


#: the built-in looks, shown in the current language (their English name finds them)
LOOKS = Choices("lut.looks", {name: name for name in BUILTIN})


class LUTApplicatorPage(Page):
    TOOL = ToolId.LUT_APPLICATOR

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._job: str | None = None
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.look_var = StringVar(_custom())
        self.lut_row = FileBox(kind="lut", on_change=lambda _p: self._schedule())
        self.first_row = FileBox(kind="lut", on_change=lambda _p: self._schedule())
        self.compare = Compare()
        self.intensity_var = DoubleVar(1.0)
        self.interp_var = StringVar("tetrahedral")
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores", "dnxhr"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "graded"))
        for var in (self.look_var, self.intensity_var, self.interp_var):
            var.trace_add("write", lambda *_: self._schedule())
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_looks(self) -> list[str]:
        return [_custom(), *LOOKS]

    def _g_interps(self) -> list[str]:
        return list(INTERPOLATIONS)

    lookChoices = Property("QVariantList", _g_looks, constant=True)  # type: ignore[assignment]
    interpChoices = Property("QVariantList", _g_interps, constant=True)  # type: ignore[assignment]

    @Slot()
    def surprise(self) -> None:
        """A built-in look at random (never "use a file")."""
        self.look_var.set(pick_other(list(LOOKS), self.look_var.get()))

    # ── behaviour ───────────────────────────────────────────────────────────
    def lut_path(self) -> str:
        look = LOOKS.get(self.look_var.get())
        if look is not None:
            return builtin_lut_path(look)
        return self.lut_row.path

    def chain(self) -> str:
        path = self.lut_path()
        if not path or not os.path.isfile(path):
            return ""
        first = self.first_row.path
        return build_chain(
            path,
            intensity=float(self.intensity_var.get()),
            interp=self.interp_var.get(),
            first=first if first and os.path.isfile(first) else "",
        )

    def _source_changed(self, path: str) -> None:
        self.compare.load(path)
        self.compare.set_filter(self.chain())
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "graded"))

    def _schedule(self) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(150, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        self.compare.set_filter(self.chain())

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        lut = self.lut_path()
        if not lut or not os.path.isfile(lut):
            dialogs.showwarning(t("lut.no_lut_title"), t("lut.no_lut_message"))
            return
        first = self.first_row.path
        if first and not os.path.isfile(first):
            dialogs.showwarning(t("lut.no_lut_title"), t("lut.first_missing"))
            return
        out = common.output_for(
            self, self.out_row, src, "graded", inputs=[lut, first] if first else [lut]
        )
        if not out:
            return
        if first:
            self.log_line(t("lut.first_log", lut=os.path.basename(first)))
        self.log_line(
            t(
                "lut.applying_lut_at_intensity_var_intensity",
                lut=os.path.basename(lut),
                intensity_var=int(float(self.intensity_var.get()) * 100),
            )
        )
        common.render(
            self,
            RenderJob(src=src, info=info, out=out, chain=self.chain(), name="LUT"),
            encoder=self.encoder,
        )
