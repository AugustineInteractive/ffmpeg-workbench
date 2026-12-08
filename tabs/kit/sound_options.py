"""The sound options of a tool that re-encodes a film: what becomes of 5.1 / 7.1
sound (kept, or mixed down to stereo with clear dialogue or Pro Logic II) and
whether AC-3 / E-AC-3 / DTS / TrueHD pass through untouched.  What they mean is
core/audio_keep.py; the page hands both values to its core builder."""

from __future__ import annotations

import tkinter as tk

from core import audio_keep
from core import ffmpeg as ff
from core.audio_keep import SURROUND_LABELS, Surround
from core.i18n import t
from core.scaling import px
from core.skins import UI_FONT
from tabs.base_tab import CLR
from tabs.kit.widgets import ChoiceBox


class SoundOptions(tk.Frame):
    """ "Surround sound: [Keep it ▾]  (this file: 5.1, DTS)" and the passthrough tick
    (left out with *passthrough* False, for a page with nothing to pass through to)."""

    def __init__(self, parent: tk.Misc, *, passthrough: bool = True) -> None:
        super().__init__(parent)
        row = tk.Frame(self)
        row.pack(fill="x")
        tk.Label(row, text=t("audio_keep.surround_label")).pack(side="left")
        self.surround = ChoiceBox(row, SURROUND_LABELS, Surround.KEEP, width=40)
        self.surround.pack(side="left", padx=px(6))
        self.found = tk.Label(row, text="", fg=CLR["fgdim"], font=(UI_FONT, 9))
        self.found.pack(side="left", padx=px(6))
        self.passthrough = tk.BooleanVar(value=False)
        if passthrough:
            tk.Checkbutton(
                self, text=t("audio_keep.passthrough"), variable=self.passthrough, anchor="w"
            ).pack(anchor="w", pady=px(2, 0))

    def choice(self) -> Surround:
        return self.surround.value

    def pass_through(self) -> bool:
        return bool(self.passthrough.get())

    def show_source(self, info: ff.MediaInfo | None) -> None:
        """Say what sound the chosen file has, when these options concern it."""
        what = audio_keep.describe(info) if info is not None else ""
        self.found.config(text=t("audio_keep.this_file", what=what) if what else "")
