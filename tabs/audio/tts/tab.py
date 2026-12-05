"""TTS Voice-Over: the page itself - made from its parts."""

from __future__ import annotations

import tkinter as tk

from core.i18n import t
from tabs.audio.tts.layout import LayoutPart
from tabs.base_tab import make_header
from tabs.kit import dialogs
from tabs.widgets import scroll_body


class TTSVoiceOverTab(LayoutPart):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._tts_audio_path = ""  # last generated TTS audio file
        self._build_ui()

    # ─────────────────────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        # ── Header ───────────────────────────────────────────────────────
        make_header(self, t("tab.tts_voice_over"), t("tts.subtitle"), icon="🗣")

        # ── Engine status banner ──────────────────────────────────────────
        self._build_engine_banner()

        # ── Scrollable body ───────────────────────────────────────────────
        inner = scroll_body(self)

        self._build_text_section(inner)
        self._build_voice_section(inner)
        self._build_settings_section(inner)
        self._build_output_section(inner)
        self._build_video_section(inner)
        self._build_extras_section(inner)
        self._build_action_buttons(inner)
        self._build_console_section(inner)

        self._update_stats()

    def load_file(self, path: str) -> bool:
        """A dropped file: a text or subtitle file becomes the script, a video
        the one to put the voice-over on."""
        if dialogs.kind_of(path) in ("text", "subtitle"):
            self._read_text_file(path)
            return True
        if dialogs.kind_of(path) != "video":
            return False
        self.mode_var.set("video")
        self._on_mode_change()
        self._set_video(path)
        return True
