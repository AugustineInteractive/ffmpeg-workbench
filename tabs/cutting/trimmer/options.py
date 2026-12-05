"""Quick Trimmer: the export options - keep the selection or cut it out, a lossless
copy or a frame-exact re-encode (its quality and fades)."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from core.i18n import t, t_or
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT, add_tooltip


class ExportOptions:
    """Cutting out always re-encodes (a lossless cut could only start on a keyframe).
    *snap* moves the start mark to the nearest keyframe."""

    def __init__(self, parent: tk.Misc, *, snap: Callable[[], object]) -> None:
        self.copy = tk.BooleanVar(value=True)
        self.crf = tk.StringVar(value="18")
        self.cut_out = tk.BooleanVar(value=False)  # remove the selection instead of keeping it
        self.fade = tk.StringVar(value="0")
        box = tk.LabelFrame(parent, text=t("section.export_options"), padx=px(14), pady=px(6))
        box.pack(fill="x", padx=px(20), pady=px(4))
        mode = tk.Frame(box)
        mode.pack(fill="x", pady=px(0, 4))
        for value, text in (
            (False, t_or("trimmer.keep_selection", "Keep the selection")),
            (True, t_or("trimmer.cut_selection_out", "Cut the selection out (keep the rest)")),
        ):
            tk.Radiobutton(
                mode, text=text, variable=self.cut_out, value=value, command=self.mode_changed
            ).pack(side="left", padx=px(0, 12))
        row = tk.Frame(box)
        row.pack(fill="x")
        self._copy_box = tk.Checkbutton(
            row,
            text=t("trimmer.stream_copy_checkbox"),
            variable=self.copy,
            font=(UI_FONT, 10),
            command=self._follow_copy,
        )
        self._copy_box.pack(side="left")
        self._snap = tk.Button(
            row, text=t("trimmer.snap_to_keyframe"), relief="flat", cursor="hand2", command=snap
        )
        add_tooltip(self._snap, t("trimmer.snap_to_keyframe_tip"))
        self._snap.pack(side="left", padx=px(16, 0))
        self._build_encode(box)

    def _build_encode(self, box: tk.LabelFrame) -> None:
        """The quality and fades, for a re-encode only."""
        self._enc_row = tk.Frame(box)
        tk.Label(self._enc_row, text=t("common.crf")).pack(side="left")
        tk.Entry(self._enc_row, textvariable=self.crf, width=4, relief="flat").pack(
            side="left", padx=px(4)
        )
        tk.Label(
            self._enc_row, text=t("trimmer.crf_hint"), fg=CLR["fgdim"], font=(UI_FONT, 8)
        ).pack(side="left")
        tk.Label(self._enc_row, text=t_or("trimmer.fade_s", "Fade (s):")).pack(
            side="left", padx=px(16, 4)
        )
        tk.Entry(self._enc_row, textvariable=self.fade, width=5, relief="flat").pack(side="left")
        tk.Label(
            self._enc_row,
            text=t_or(
                "trimmer.fade_hint", "(in and out - or a dip to black where the cut is joined)"
            ),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(side="left", padx=px(4, 0))

    def flip_cut_out(self) -> None:
        self.cut_out.set(not self.cut_out.get())
        self.mode_changed()

    def mode_changed(self) -> None:
        if self.cut_out.get():
            self.copy.set(False)
            self._copy_box.config(state="disabled")
        else:
            self._copy_box.config(state="normal")
        self._follow_copy()

    def _follow_copy(self) -> None:
        if self.copy.get():
            self._enc_row.pack_forget()
            self._snap.pack(side="left", padx=px(16, 0))
        else:
            self._enc_row.pack(fill="x", pady=px(4))
            self._snap.pack_forget()

    def crf_value(self) -> str:
        return (self.crf.get() or "18").strip()

    def fade_value(self) -> float:
        """The fade's length (0 when it isn't a number)."""
        try:
            return max(0.0, float(self.fade.get().strip().replace(",", ".") or 0))
        except ValueError:
            return 0.0
