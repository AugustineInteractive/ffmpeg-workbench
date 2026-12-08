"""gui/pages/visuals/bg_remove.py - Background Remover

A person (or the main subject) cut out of a video by AI, no green screen
needed, and the background made see-through or replaced (core/ops/cutout.py),
optionally lit and coloured to match what is put behind - or the mask on its own.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Property, Signal

from core.i18n import Labels, t_or
from core.queue_manager import TaskContext
from core.tools import ToolId
from gui.kit.page import FileBox
from gui.kit.var import BooleanVar, DoubleVar, IntVar, StringVar
from gui.kit.vision_page import VisionPage
from gui.kit.widgets import ColourBox

if TYPE_CHECKING:  # needs the Vision pack: imported once it's ready
    from core.ops.cutout import Cutout
    from core.vision.frames import Output

MODELS = Labels(
    "bg_remove.model",
    {
        "people": "People - fast, fine hair (presenters, selfies, dancers)",
        "anything": "Anything - the main subject (products, pets, cars); slower",
    },
)
BACKGROUNDS = Labels(
    "bg_remove.background",
    {
        "transparent": "See-through (for editing - .webm, .mov or .mkv)",
        "colour": "A colour",
        "blur": "The background, blurred",
        "grey": "The background, in black and white (colour pop)",
        "mask": "Just the mask: white subject on black (a matte for editors)",
        "image": "A picture",
        "video": "A video (loops if shorter)",
    },
)
PROBLEMS = Labels(
    "bg_remove.problem",
    {
        "no_picture": "Choose the picture or video to put behind.",
        "not_alpha": "A see-through video must be saved as .webm, .mov or .mkv.",
    },
)


class BackgroundRemoverPage(VisionPage):
    TOOL = ToolId.BACKGROUND_REMOVER
    SUFFIX = "cutout"
    NAME = "Background Remover"

    backChanged = Signal()

    def build_settings(self) -> None:
        self.picture_var = StringVar()
        self.model_var = StringVar(MODELS["people"])
        self.back_var = StringVar(BACKGROUNDS["transparent"])
        self.colour = ColourBox("#00B140", on_change=lambda _c: self.changed())
        self.picture_row = FileBox(
            self.picture_var, kind="visual", on_change=lambda _p: self.changed()
        )
        self.blur_var = IntVar(25)
        self.shrink_var = IntVar(0)
        self.feather_var = IntVar(1)
        self.steady_var = DoubleVar(0.3)
        self.match_var = BooleanVar(True)
        self.match_strength = DoubleVar(0.6)
        self.grain_var = BooleanVar(False)
        for var in (
            self.model_var,
            self.blur_var,
            self.shrink_var,
            self.feather_var,
            self.steady_var,
            self.match_var,
            self.match_strength,
            self.grain_var,
        ):
            var.trace_add("write", lambda *_: self.changed())
        self.back_var.trace_add("write", lambda *_: self._background_changed())

    def settings_ready(self) -> None:
        self._background_changed()

    # what the QML shows ────────────────────────────────────────────────────
    def _g_lists(self) -> dict[str, list[str]]:
        return {"models": list(MODELS.values()), "backgrounds": list(BACKGROUNDS.values())}

    def _g_back(self) -> str:
        return self._back()

    lists = Property("QVariantMap", _g_lists, constant=True)  # type: ignore[assignment]
    backKind = Property(str, _g_back, notify=backChanged)  # type: ignore[assignment]

    # ────────────────────────────────────────────────────────────────────────
    def _back(self) -> str:
        return BACKGROUNDS.code_of(self.back_var.get(), "transparent")

    def settings(self) -> Cutout:
        from core.ops.cutout import Cutout

        return Cutout(
            model=MODELS.code_of(self.model_var.get(), "people"),
            background=self._back(),
            colour=self.colour.colour,
            picture=self.picture_var.get().strip(),
            blur=int(self.blur_var.get()),
            steady=float(self.steady_var.get()),
            shrink=int(self.shrink_var.get()),
            feather=int(self.feather_var.get()),
            match=float(self.match_strength.get()) if self.match_var.get() else 0.0,
            match_grain=bool(self.grain_var.get()),
        )

    def _background_changed(self) -> None:
        self.backChanged.emit()
        current = self.out_row.path
        if current and (self._back() == "transparent") != current.lower().endswith(
            (".webm", ".mov", ".mkv")
        ):
            self.out_row.set(self.suggest())
        self.changed()

    def suggest(self) -> str:
        src = self.src_row.path
        if not src:
            return ""
        see_through = BACKGROUNDS.code_of(self.back_var.get(), "") == "transparent"
        return self.suggest_output(src, self.SUFFIX, ".webm" if see_through else ".mp4")

    def preview_frame(self, path: str, at: float, max_side: int, chosen: Cutout) -> object:
        from core.ops import cutout

        return cutout.preview(path, at, chosen, max_side=max_side)

    def check(self, out: str, chosen: Cutout) -> str:
        from core.ops import cutout

        problem = cutout.check(chosen, out)
        return PROBLEMS[problem] if problem else ""

    def work(self, src: str, part: str, how: Output, ctx: TaskContext, chosen: Cutout) -> None:
        from core.ops import cutout

        ctx.log(t_or("bg_remove.working", "Cutting out every frame…"))
        cutout.run(src, part, chosen, how, progress=ctx.progress, cancelled=ctx.cancelled)
