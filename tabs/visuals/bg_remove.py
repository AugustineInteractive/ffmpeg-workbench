"""
tabs/visuals/bg_remove.py - Background Remover: a person (or the main
subject) cut out of a video by AI, no green screen needed, and the
background made see-through or replaced (core/ops/cutout.py), optionally
lit and coloured to match what is put behind - or the mask on its own.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from core.i18n import Labels, t_or
from core.queue_manager import TaskContext
from core.scaling import px
from tabs.kit.tktyped import on_write, set_enabled
from tabs.kit.vision_page import VisionPage
from tabs.kit.widgets import ColourButton
from tabs.widgets import FileRow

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


class BackgroundRemoverTab(VisionPage):
    TITLE = ("tab.background_remover", "Background Remover")
    BLURB = (
        "toolinfo.background_remover",
        "Cut out the person or main subject - no green screen needed - then make the "
        "background see-through or put something else behind.",
    )
    ICON = "🪄"
    AFTER = ("bg_remove.after", "Cut out")
    RENDER = ("bg_remove.render", "🪄  REMOVE BACKGROUND")
    SUFFIX = "cutout"
    TOOL = "Background Remover"

    def build_settings(self, body: tk.Misc) -> None:
        self.picture_var = tk.StringVar()
        box = tk.LabelFrame(
            body, text=f" {t_or('bg_remove.options', 'Cut-out')} ", padx=px(12), pady=px(8)
        )
        box.pack(fill="x", padx=px(20), pady=px(4))
        self.model_var = tk.StringVar(value=MODELS["people"])
        model = ttk.Combobox(
            box,
            textvariable=self.model_var,
            values=list(MODELS.values()),
            state="readonly",
            width=56,
        )
        model.bind("<<ComboboxSelected>>", lambda _e: self.changed())
        self.form_row(box, 0, t_or("bg_remove.find", "Find:"), model)
        self.back_var = tk.StringVar(value=BACKGROUNDS["transparent"])
        back = ttk.Combobox(
            box,
            textvariable=self.back_var,
            values=list(BACKGROUNDS.values()),
            state="readonly",
            width=44,
        )
        back.bind("<<ComboboxSelected>>", lambda _e: self._background_changed())
        self.colour = ColourButton(
            box, "#00B140", show_hex=True, width=9, on_change=lambda _c: self.changed()
        )
        self.form_row(box, 1, t_or("bg_remove.behind", "Behind it:"), back, self.colour)
        self.picture_row = FileRow(
            box, t_or("bg_remove.picture", "Picture or video:"), self.picture_var,
            kind="visual", on_change=lambda _p: self.changed(),
        )  # fmt: skip
        self.picture_row.grid(row=2, column=0, columnspan=3, sticky="ew", pady=px(2))
        self.blur_var = tk.IntVar(value=25)
        self.shrink_var = tk.IntVar(value=0)
        self.feather_var = tk.IntVar(value=1)
        self.steady_var = tk.DoubleVar(value=0.3)
        for row, (label, var, lo, hi, step) in enumerate(
            (
                (t_or("bg_remove.blur", "Background blur:"), self.blur_var, 3, 80, 1),
                (t_or("bg_remove.shrink", "Pull the edge in (px):"), self.shrink_var, 0, 12, 1),
                (t_or("bg_remove.feather", "Soften the edge (px):"), self.feather_var, 0, 12, 1),
                (
                    t_or("bg_remove.steady", "Steadiness (less flicker):"),
                    self.steady_var,
                    0.0,
                    0.8,
                    0.05,
                ),
            ),
            start=3,
        ):
            self.form_row(box, row, label, self._slider(box, var, lo, hi, step))
        self._build_match(body)

    def _slider(
        self, box: tk.Misc, var: tk.IntVar | tk.DoubleVar, lo: float, hi: float, step: float
    ) -> tk.Scale:
        return tk.Scale(
            box, variable=var, from_=lo, to=hi, resolution=step, orient="horizontal",
            length=px(220), command=lambda _v: self.changed(),
        )  # fmt: skip

    def _build_match(self, body: tk.Misc) -> None:
        box = tk.LabelFrame(
            body,
            text=f" {t_or('bg_remove.match_title', 'Match the scene')} ",
            padx=px(12),
            pady=px(6),
        )
        box.pack(fill="x", padx=px(20), pady=px(4))
        self.match_var = tk.BooleanVar(value=True)
        self.match_box = tk.Checkbutton(
            box,
            text=t_or(
                "bg_remove.match",
                "Light and colour the person like the picture or video behind them",
            ),
            variable=self.match_var,
            command=self.changed,
        )
        self.match_box.grid(row=0, column=0, columnspan=3, sticky="w")
        self.match_strength = tk.DoubleVar(value=0.6)
        self._match_slider = self._slider(box, self.match_strength, 0.1, 1.0, 0.05)
        self.form_row(box, 1, t_or("bg_remove.match_strength", "How much:"), self._match_slider)
        self.grain_var = tk.BooleanVar(value=False)
        self._grain_box = tk.Checkbutton(
            box,
            text=t_or("bg_remove.grain", "Add the scene's grain"),
            variable=self.grain_var,
            command=self.changed,
        )
        self._grain_box.grid(row=2, column=0, columnspan=3, sticky="w")
        on_write(self.match_var, self._sync_match)

    def settings_ready(self) -> None:
        self._background_changed()

    def settings(self) -> Cutout:
        from core.ops.cutout import Cutout

        return Cutout(
            model=MODELS.code_of(self.model_var.get(), "people"),
            background=BACKGROUNDS.code_of(self.back_var.get(), "transparent"),
            colour=self.colour.colour,
            picture=self.picture_var.get().strip(),
            blur=int(self.blur_var.get()),
            steady=float(self.steady_var.get()),
            shrink=int(self.shrink_var.get()),
            feather=int(self.feather_var.get()),
            match=float(self.match_strength.get()) if self.match_var.get() else 0.0,
            match_grain=bool(self.grain_var.get()),
        )

    def _sync_match(self) -> None:
        """Matching's strength and grain need a picture or video behind, and matching on."""
        back = BACKGROUNDS.code_of(self.back_var.get(), "transparent")
        on = back in ("image", "video") and self.match_var.get()
        set_enabled(on, self._match_slider, self._grain_box)

    def _background_changed(self) -> None:
        back = BACKGROUNDS.code_of(self.back_var.get(), "transparent")
        self.colour.configure(state="normal" if back == "colour" else "disabled")
        if back in ("image", "video"):
            self.picture_row.grid()
            self.match_box.configure(state="normal")
        else:
            self.picture_row.grid_remove()
            self.match_box.configure(state="disabled")
        self._sync_match()
        current = self.out_row.path
        if current and (back == "transparent") != current.lower().endswith(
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
