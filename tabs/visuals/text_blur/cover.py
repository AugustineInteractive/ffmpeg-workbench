"""Text Blurrer: the person's own logo or words on top of what was hidden."""

from __future__ import annotations

import contextlib
import os
import tkinter as tk
from collections.abc import Callable

from core.i18n import t
from core.ops.region_blur import Cover
from core.scaling import px
from tabs.widgets import FileRow


class CoverBox:
    """The "Cover" choice in *box* (rows 2-3): off, a picture, or words, with
    their size and opacity; *refresh()* after any change."""

    def __init__(self, box: tk.LabelFrame, refresh: Callable[[], object]) -> None:
        self._box = box
        self._refresh = refresh
        self.cover_var = tk.BooleanVar(value=False)
        self.cover_check = tk.Checkbutton(
            box, text=t("text_blur.cover"), variable=self.cover_var, command=self.toggled,
        )  # fmt: skip
        self.cover_check.grid(row=2, column=0, columnspan=3, sticky="w")
        self.cover_box = tk.Frame(box)
        self.cover_kind = tk.StringVar(value="image")
        kinds = tk.Frame(self.cover_box)
        kinds.pack(anchor="w")
        for value, label in (
            ("image", t("text_blur.cover_image")),
            ("text", t("text_blur.cover_text")),
        ):
            tk.Radiobutton(
                kinds,
                text=label,
                value=value,
                variable=self.cover_kind,
                command=self.toggled,
            ).pack(side="left", padx=px(0, 10))
        self.cover_image = FileRow(
            self.cover_box, t("text_blur.cover_file"), kind="image",
            on_change=lambda _p: self._refresh(),
        )  # fmt: skip
        self.cover_text_var = tk.StringVar()
        self.cover_text_row = tk.Frame(self.cover_box)
        tk.Label(self.cover_text_row, text=t("text_blur.cover_words")).pack(side="left")
        entry = tk.Entry(self.cover_text_row, textvariable=self.cover_text_var, width=30)
        entry.pack(side="left", padx=px(6))
        entry.bind("<KeyRelease>", lambda _e: self._typed())
        sizes = tk.Frame(self.cover_box)
        sizes.pack(side="bottom", anchor="w")
        self.cover_fill_var = tk.DoubleVar(value=0.85)
        self.cover_alpha_var = tk.DoubleVar(value=1.0)
        for var, lo, label in (
            (self.cover_fill_var, 0.3, t("text_blur.cover_size")),
            (self.cover_alpha_var, 0.2, t("text_blur.cover_opacity")),
        ):
            tk.Scale(
                sizes, variable=var, from_=lo, to=1.0, resolution=0.05, orient="horizontal",
                length=px(150), label=label, command=lambda _v: self._refresh(),
            ).pack(side="left", padx=px(0, 10))  # fmt: skip
        self._typed_job: str | None = None

    def toggled(self) -> None:
        if self.cover_var.get():
            self.cover_box.grid(row=3, column=0, columnspan=3, sticky="we", padx=px(20, 0))
            image = self.cover_kind.get() == "image"
            (self.cover_text_row.pack_forget if image else self.cover_image.pack_forget)()
            (self.cover_image if image else self.cover_text_row).pack(
                fill="x", anchor="w", pady=px(2)
            )
        else:
            self.cover_box.grid_remove()
        self._refresh()

    def _typed(self) -> None:
        if self._typed_job is not None:
            with contextlib.suppress(tk.TclError):
                self._box.after_cancel(self._typed_job)
        self._typed_job = self._box.after(400, self._refresh)

    def cover(self) -> Cover:
        """What goes on top of the hidden boxes (nothing unless asked for)."""
        if not self.cover_var.get():
            return Cover()
        fill, alpha = float(self.cover_fill_var.get()), float(self.cover_alpha_var.get())
        if self.cover_kind.get() == "image":
            image = self.cover_image.path
            return Cover(image=image if os.path.isfile(image) else "", fill=fill, opacity=alpha)
        return Cover(text=self.cover_text_var.get(), fill=fill, opacity=alpha)
