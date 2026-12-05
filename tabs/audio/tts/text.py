"""TTS Voice-Over: the text box - typing, pasting, loading a text file, the counts."""

from __future__ import annotations

import logging
import tkinter as tk

from core.i18n import t
from tabs.audio.tts.shared import WORDS_PER_MINUTE_BASE
from tabs.audio.tts.state import VoiceOverState
from tabs.kit import dialogs

logger = logging.getLogger("crossfader.audio.tts")


class TextPart(VoiceOverState):
    """TTS Voice-Over: the text box - typing, pasting, loading a text file, the counts."""

    # ─────────────────────────────────────────────────────────────────────
    #  Helpers
    # ─────────────────────────────────────────────────────────────────────
    def _clear_placeholder(self, event: object) -> None:
        content = self.text_box.get("1.0", "end-1c")
        if content.startswith("Type or paste your script here"):
            self.text_box.delete("1.0", "end")

    def _clear_text(self) -> None:
        self.text_box.delete("1.0", "end")
        self._update_stats()

    def _paste_text(self) -> None:
        try:
            text = self.clipboard_get()
            self.text_box.insert(tk.INSERT, text)
            self._update_stats()
        except tk.TclError:
            logger.debug("_paste_text: best-effort step failed", exc_info=True)

    def _load_text_file(self) -> None:
        p = dialogs.askopenfilename(
            filetypes=[(t("tts.text_files"), "*.txt *.srt *.md"), ("All", t("ducker.item_2"))]
        )
        if p:
            self._read_text_file(p)

    def _read_text_file(self, p: str) -> None:
        if p:
            with open(p, encoding="utf-8", errors="replace") as f:
                self.text_box.delete("1.0", "end")
                self.text_box.insert("1.0", f.read())
            self._update_stats()

    def _text_modified(self, _event: tk.Event[tk.Misc] | None = None) -> None:
        if self.text_box.edit_modified():
            self.text_box.edit_modified(False)
            self._update_stats()

    def _update_stats(self) -> None:
        content = self._get_text()
        chars = len(content)
        words = len(content.split()) if content.strip() else 0
        # Estimate duration based on rate
        wpm = (
            WORDS_PER_MINUTE_BASE * (1 + self.rate_var.get() / 100)
            if hasattr(self, "rate_var")
            else WORDS_PER_MINUTE_BASE
        )
        wpm = max(60, wpm)
        secs = (words / wpm) * 60 if words else 0
        m, s = divmod(int(secs), 60)
        dur_str = f"{m}m {s:02d}s" if m else f"{s}s"
        self._stats_lbl.config(
            text=t("tts.chars_chars_words_words_dur_str", chars=chars, words=words, dur_str=dur_str)
        )

    def _get_text(self) -> str:
        t = self.text_box.get("1.0", "end-1c").strip()
        if t.startswith("Type or paste your script here"):
            return ""
        return t
