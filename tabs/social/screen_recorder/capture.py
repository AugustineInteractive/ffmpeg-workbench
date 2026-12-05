"""Screen Recorder: what to record - sound devices, an area or a window, where the file
goes."""

from __future__ import annotations

import os
import sys
import tkinter as tk
from tkinter import messagebox

from core.i18n import t
from core.recorder import Region
from core.scaling import px
from tabs.base_tab import CLR
from tabs.social.screen_recorder.shared import LOADING_DEVICES, NO_AUDIO, AreaSelector, WindowPicker
from tabs.social.screen_recorder.state import RecorderState


class CapturePart(RecorderState):
    """Screen Recorder: what to record - sound devices, an area or a window, where the file"""

    # ─────────────────────────────────────────────────────────────────────────
    #  Audio Hardware Scanning
    # ─────────────────────────────────────────────────────────────────────────
    def _load_audio_devices(self) -> None:
        """Worker thread: find audio sources (incl. the computer's own sound)."""
        from core import recorder

        sources = recorder.audio_sources()
        self.after(0, lambda: self._update_audio_dropdowns(sources))

    def _update_audio_dropdowns(self, sources: list[tuple[str, str]]) -> None:
        from core import recorder

        self._audio_ids = {label: sid for sid, label in sources}
        labels = [NO_AUDIO] + [label for _sid, label in sources]
        try:
            self.cb_audio1.config(values=labels)
            self.cb_audio2.config(values=labels)
            system = recorder.system_sound_source(sources)
            self.audio_src1_var.set(
                next((label for sid, label in sources if sid == system), NO_AUDIO)
            )
            self.audio_src2_var.set(NO_AUDIO)
        except tk.TclError:
            pass

    def _audio_choice(self, var: tk.StringVar) -> str:
        label = var.get()
        if not label or label in (NO_AUDIO, LOADING_DEVICES):
            return ""
        return getattr(self, "_audio_ids", {}).get(label, label)

    # ─────────────────────────────────────────────────────────────────────────
    #  Mode toggle (desktop vs window)
    # ─────────────────────────────────────────────────────────────────────────
    def _on_mode_change(self) -> None:
        if self.capture_mode_var.get() == "desktop":
            self.region_row.pack(fill="x", pady=px(6, 0))
            self.window_row.pack_forget()
        else:
            self.region_row.pack_forget()
            self.window_row.pack(fill="x", pady=px(6, 0))

    # ─────────────────────────────────────────────────────────────────────────
    #  Region selection
    # ─────────────────────────────────────────────────────────────────────────
    def _pick_area(self) -> None:
        AreaSelector(self, self._set_region)

    def _set_region(self, x: int, y: int, w: int, h: int) -> None:
        self.selected_region = (x, y, w, h)
        self.lbl_region.config(
            text=t("screen_recorder.w_h_at_x_y", w=w, h=h, x=x, y=y), fg=CLR["green"]
        )
        self.log(
            self.console, t("screen_recorder.target_region_w_h_at_offset_x", w=w, h=h, x=x, y=y)
        )

    def _reset_area(self) -> None:
        self.selected_region = None
        self.lbl_region.config(text=t("screen_recorder.current_full_screen"), fg=CLR["fgdim"])

    # ─────────────────────────────────────────────────────────────────────────
    #  Window click-to-pick
    # ─────────────────────────────────────────────────────────────────────────
    def _pick_window_studio(self) -> None:
        if sys.platform != "win32":
            messagebox.showinfo(t("msg.os_limitation_title"), t("msg.window_capture_windows_only"))
            return
        WindowPicker(self, self._set_window_title)

    def _set_window_title(self, title: str, rect: Region | None = None) -> None:
        self.window_title_var.set(title)
        self._window_rect = rect
        self.lbl_window.config(text=f"✔ {title[:40]}")
        self.log(self.console, t("screen_recorder.window_selected_title", title=title))

    def _resolve_output_path(self, ext: str) -> str:
        from core import recorder

        folder = self.out_folder_var.get().strip() or recorder.default_folder()
        os.makedirs(folder, exist_ok=True)
        return recorder.recording_name(folder, self.out_template_var.get(), ext)
