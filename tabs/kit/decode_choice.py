"""
tabs/kit/decode_choice.py - Settings › Behaviour, "Decode video with": what
decodes the video every tool reads (core/hwdecode.py).

The choices are Automatic (the graphics card when it can), the processor only,
and each way of using the graphics card that works on this computer - learned in
the background, so the list grows once that is known.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import ttk

from core import hwdecode, settings
from core.i18n import Labels, t
from core.scaling import px
from core.settings import VideoDecode

DECODE_LABELS = Labels(
    "behaviour.decode",
    {
        VideoDecode.AUTO: "The graphics card when it can (recommended)",
        VideoDecode.CPU: "The processor only",
        VideoDecode.CUDA: "NVIDIA (CUDA / NVDEC)",
        VideoDecode.VAAPI: "VA-API (Linux, Intel / AMD)",
        VideoDecode.QSV: "Intel (Quick Sync)",
        VideoDecode.AMF: "AMD (AMF)",
        VideoDecode.D3D11VA: "Direct3D 11 (D3D11VA)",
        VideoDecode.D3D12VA: "Direct3D 12 (D3D12VA)",
        VideoDecode.DXVA2: "DirectX (DXVA2, older cards)",
        VideoDecode.VIDEOTOOLBOX: "Apple (VideoToolbox)",
        VideoDecode.VULKAN: "Vulkan",
    },
)


class DecodeChoice(tk.Frame):
    """The drop-down and a line saying what was found.  *save(choice)* keeps a new
    choice (the panel's own saving, with its "Saved." message)."""

    def __init__(self, parent: tk.Misc, save: Callable[[VideoDecode], object]) -> None:
        super().__init__(parent)
        self._save = save
        self._current = settings.HW_DECODE.get()
        self._var = tk.StringVar(value=DECODE_LABELS[self._current])
        self.box = ttk.Combobox(self, textvariable=self._var, state="readonly", width=44)
        self.box.bind("<<ComboboxSelected>>", lambda _e: self._picked())
        self.box.pack(anchor="w")
        self.note = tk.Label(self, text="", anchor="w", justify="left", wraplength=px(520))
        self.note.pack(anchor="w", pady=px(2, 0))
        found = hwdecode.peek_working()
        self.show(found)
        if found is None:
            hwdecode.when_known(self._known)

    def show(self, found: Sequence[VideoDecode] | None) -> None:
        """List the choices: Automatic, the processor, then each API in *found*
        (None: not known yet)."""
        codes = [VideoDecode.AUTO, VideoDecode.CPU, *(found or ())]
        if self._current not in codes:
            codes.append(self._current)  # chosen before, not found now: still shown
        self.box.configure(values=[DECODE_LABELS[c] for c in codes])
        self._var.set(DECODE_LABELS[self._current])
        self.note.configure(text=self._note(found))

    @staticmethod
    def _note(found: Sequence[VideoDecode] | None) -> str:
        if found is None:
            return t("behaviour.decode_looking")
        if not found:
            return t("behaviour.decode_none")
        names = ", ".join(DECODE_LABELS[c] for c in found)
        return t("behaviour.decode_found", names=names)

    def _known(self, found: tuple[VideoDecode, ...]) -> None:
        if self.winfo_exists():
            self.show(found)

    def _picked(self) -> None:
        code = DECODE_LABELS.code_of(self._var.get(), self._current)
        self._current = VideoDecode(code)
        self._save(self._current)
