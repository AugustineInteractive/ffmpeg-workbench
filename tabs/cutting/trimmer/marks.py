"""Quick Trimmer: the "Clip boundaries" box - keep from, keep until, and the preview
time (each settable from the preview), beside the frame on show."""

from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable
from functools import partial

from core.i18n import t
from core.scaling import px
from tabs import framestep
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.cutting.trimmer.timeline import Marks, fmt_time
from tabs.widgets import FramePreview


class MarksBox:
    """*typed* after a mark is typed (or set from the preview time); *scrubbed(t)*
    as the preview slider moves; *show_frame* opens the player at the preview time;
    *fps()* is the video's frame rate (for , and . frame steps)."""

    def __init__(
        self,
        parent: tk.Misc,
        marks: Marks,
        *,
        typed: Callable[..., object],
        scrubbed: Callable[[str], object],
        show_frame: Callable[[], object],
        fps: Callable[[], float],
    ) -> None:
        self._marks = marks
        self._typed = typed
        box = tk.LabelFrame(
            parent, text=t("trimmer.clip_boundaries_section"), padx=px(14), pady=px(8)
        )
        box.pack(fill="x", padx=px(20), pady=px(4))
        self.preview = FramePreview(box, width=320, height=180)
        self.preview.pack(side="right", anchor="n", padx=px(12, 0))
        for var, keys in (
            (marks.start, ("trimmer.keep_from_label", "trimmer.set_to_preview_start", "trimmer.start_handle_hint")),
            (marks.end, ("trimmer.keep_until_label", "trimmer.set_to_preview_end", "trimmer.end_handle_hint")),
        ):  # fmt: skip
            self._mark_row(box, var, *keys)
        row = tk.Frame(box)
        row.pack(fill="x", pady=px(8))
        tk.Label(
            row,
            text=t("trimmer.preview_time_label"),
            font=(UI_FONT, 10, "bold"),
            width=14,
            anchor="e",
        ).pack(side="left")
        # the button and time stay on the right; the slider takes whatever width is left
        tk.Button(
            row,
            text=t("trimmer.show_frame_button"),
            bg=CLR["accent"],
            fg="white",
            command=show_frame,
        ).pack(side="right", padx=px(8))
        self.scrub_lbl = tk.Label(
            row, text="00:00.00", fg=CLR["accent"], font=(MONO_FONT, 10), width=9
        )
        self.scrub_lbl.pack(side="right")
        self.slider = tk.Scale(
            row,
            variable=marks.scrub,
            from_=0,
            to=100,
            resolution=0.001,
            orient="horizontal",
            length=px(200),
            command=scrubbed,
            highlightthickness=0,
        )
        self.slider.pack(side="left", padx=px(6), fill="x", expand=True)
        # , and . step a frame (then [ Set to Preview Time ] or i / o for frame-exact cuts)
        framestep.slider(self.slider, fps)

    def _mark_row(
        self, box: tk.Misc, var: tk.StringVar, label: str, button: str, hint: str
    ) -> None:
        row = tk.Frame(box)
        row.pack(fill="x", pady=px(2))
        tk.Label(row, text=t(label), font=(UI_FONT, 10, "bold"), width=14, anchor="e").pack(
            side="left"
        )
        entry = tk.Entry(row, textvariable=var, width=12, font=(MONO_FONT, 10), relief="flat")
        entry.pack(side="left", padx=px(6))
        entry.bind("<Return>", self._typed)
        entry.bind("<FocusOut>", self._typed)
        tk.Button(
            row, text=t(button), bg=CLR["panel"], fg="white", command=partial(self.mark_here, var)
        ).pack(side="left", padx=px(4))
        tk.Label(row, text=t(hint), fg=CLR["fgdim"], font=(UI_FONT, 8)).pack(side="left")

    def mark_here(self, var: tk.StringVar) -> None:
        """Set a mark (start or end) to the preview time."""
        var.set(fmt_time(self._marks.scrub.get()))
        self._typed()

    def show_scrub(self, at: float) -> None:
        with contextlib.suppress(ValueError, tk.TclError):
            self.scrub_lbl.config(text=fmt_time(at))
