"""What every part of the Screen Recorder uses: helpers, constants and the log."""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from collections.abc import Callable
from enum import StrEnum
from tkinter import messagebox
from typing import NamedTuple

from core.i18n import Labels, t
from core.recorder import Region
from core.scaling import px
from tabs.base_tab import UI_FONT
from tabs.kit.tktyped import overlay

# ─────────────────────────────────────────────────────────────────────────────
#  Region selector overlay
# ─────────────────────────────────────────────────────────────────────────────


#: the audio-device lists' entries that aren't devices (the rest are the devices' names)
NO_AUDIO = "None"
LOADING_DEVICES = "Loading devices..."


class RecordCodec(StrEnum):
    AUTO = "auto"
    X264 = "x264"
    X265 = "x265"
    NVENC_H264 = "nvenc_h264"
    NVENC_HEVC = "nvenc_hevc"
    AMF_H264 = "amf_h264"
    SVTAV1 = "svtav1"


class Chroma(StrEnum):
    STANDARD = "yuv420p"
    FULL = "yuv444p"  # every pixel's own colour: sharper text, bigger files


class _RecordCodecInfo(NamedTuple):
    """One row of RECORD_CODECS: how it's named, codec, hardware (auto/off)."""

    label: str
    codec: str
    hw: str


#: codec choice -> (what the drop-down shows, codec family, hardware)
RECORD_CODECS = {
    RecordCodec.AUTO: _RecordCodecInfo("Auto (GPU when available)", "h264", "auto"),
    RecordCodec.X264: _RecordCodecInfo("libx264 (CPU - High Compatibility)", "h264", "off"),
    RecordCodec.X265: _RecordCodecInfo("libx265 (CPU - High Efficiency)", "hevc", "off"),
    RecordCodec.NVENC_H264: _RecordCodecInfo("h264_nvenc (NVIDIA GPU)", "h264", "nvenc"),
    RecordCodec.NVENC_HEVC: _RecordCodecInfo("hevc_nvenc (NVIDIA GPU)", "hevc", "nvenc"),
    RecordCodec.AMF_H264: _RecordCodecInfo("h264_amf (AMD GPU)", "h264", "amf"),
    RecordCodec.SVTAV1: _RecordCodecInfo("libsvtav1 (AV1 - Next Gen)", "av1", "off"),
}


#: the codec choices, shown in the current language
CODEC_LABELS = Labels(
    "screen_recorder.codecs", {c: spec.label for c, spec in RECORD_CODECS.items()}
)


class AreaSelector(tk.Toplevel):
    """Transparent overlay for clicking and dragging to select a screen region."""

    def __init__(self, master: tk.Misc, callback: Callable[[int, int, int, int], object]) -> None:
        super().__init__(master)
        overlay(self, 0.3)
        self.config(bg="black", cursor="cross")
        self.overrideredirect(True)

        self.callback = callback
        self.start_x = self.start_y = 0
        self.rect = 0  # the rectangle's canvas id, while dragging

        self.canvas = tk.Canvas(self, cursor="cross", bg="grey", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.bind("<Escape>", lambda e: self.destroy())

    def on_press(self, event: tk.Event[tk.Misc]) -> None:
        self.start_x, self.start_y = event.x, event.y
        self.rect = self.canvas.create_rectangle(
            self.start_x, self.start_y, 1, 1, outline="red", width=px(3)
        )

    def on_drag(self, event: tk.Event[tk.Misc]) -> None:
        self.canvas.coords(self.rect, self.start_x, self.start_y, event.x, event.y)

    def on_release(self, event: tk.Event[tk.Misc]) -> None:
        x1, y1 = self.start_x, self.start_y
        x2, y2 = event.x, event.y
        rx, ry = min(x1, x2), min(y1, y2)
        rw, rh = abs(x1 - x2), abs(y1 - y2)
        if rw % 2 != 0:
            rw -= 1
        if rh % 2 != 0:
            rh -= 1
        self.callback(rx, ry, rw, rh)
        self.destroy()


# ─────────────────────────────────────────────────────────────────────────────
#  Window click-to-pick overlay
# ─────────────────────────────────────────────────────────────────────────────
class WindowPicker(tk.Toplevel):
    """
    Near-invisible fullscreen overlay.  Click on any window to capture its
    title.  After the overlay closes we query WindowFromPoint so the correct
    window (not the overlay) is identified.
    """

    def __init__(self, master: tk.Misc, callback: Callable[[str, Region | None], object]) -> None:
        super().__init__(master)
        self._master = master
        self.callback = callback

        overlay(self, 0.05)
        self.config(bg="#000000", cursor="hand2")
        self.overrideredirect(True)

        # Instruction banner centred on screen
        banner = tk.Frame(self, bg="#1a1a2e", padx=px(30), pady=px(20))
        banner.place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(
            banner,
            text=t("screen_recorder.click_on_the_window_you_want_to_record"),
            font=(UI_FONT, 18, "bold"),
            bg="#1a1a2e",
            fg="white",
        ).pack()
        tk.Label(
            banner,
            text=t("screen_recorder.press_esc_to_cancel"),
            font=(UI_FONT, 10),
            bg="#1a1a2e",
            fg="#aaaaaa",
        ).pack(pady=px(6, 0))

        self.bind("<ButtonPress-1>", self._on_click)
        self.bind("<Escape>", lambda e: self.destroy())

    def _on_click(self, event: tk.Event[tk.Misc]) -> None:
        sx, sy = event.x_root, event.y_root
        # Destroy FIRST so the overlay is gone before WindowFromPoint runs
        self.destroy()
        # Give Windows a couple frames to remove the overlay from z-order
        self._master.after(120, lambda: self._resolve_window(sx, sy))

    def _resolve_window(self, sx: int, sy: int) -> None:
        if sys.platform != "win32":
            return

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        class RECT(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        GA_ROOT = 2
        pt = POINT(sx, sy)
        hwnd = ctypes.windll.user32.WindowFromPoint(pt)
        hwnd = ctypes.windll.user32.GetAncestor(hwnd, GA_ROOT)

        buf = ctypes.create_unicode_buffer(512)
        ctypes.windll.user32.GetWindowTextW(hwnd, buf, 512)
        title = buf.value.strip()

        # Capture the window's screen rect so we can use desktop-region capture
        # (immune to title changes that happen when the user navigates tabs).
        rect = RECT()
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
        x = rect.left
        y = rect.top
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        win_rect = (x, y, w, h) if (w > 0 and h > 0) else None

        if title or win_rect:
            self.callback(title, win_rect)
        else:
            messagebox.showwarning(
                t("common.warning"),
                t("screen_recorder.couldn_t_read_a_title_from_that"),
            )
