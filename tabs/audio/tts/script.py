"""TTS Voice-Over: the Script box - typing, pasting, loading a text file, and
its counts (with how long it takes to say)."""

from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable

from core import tts as tts_core
from core.i18n import t
from core.scaling import px
from tabs.audio.tts.shared import WORDS_PER_MINUTE_BASE
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit import dialogs
from tabs.kit.tktyped import linked_scrollbar

logger = logging.getLogger("crossfader.audio.tts")

#: the hint the box starts with (cleared when it's clicked; never spoken)
PLACEHOLDER = "Type or paste your script here"


class ScriptBox:
    """*rate* is the speed slider's offset (percent), for the time estimate."""

    def __init__(self, parent: tk.Misc, rate: Callable[[], int]) -> None:
        self._rate = rate
        box = tk.LabelFrame(
            parent, text=f"  📝  {t('tts.script_section')}  ", padx=px(14), pady=px(8)
        )
        box.pack(fill="x", padx=px(16), pady=px(6))
        bar = tk.Frame(box)
        bar.pack(fill="x", pady=px(0, 4))
        for key, command in (
            ("tts.load_file_button", self._load),
            ("tts.clear_button", self.clear),
            ("tts.paste_button", self.paste),
        ):
            tk.Button(bar, text=t(key), command=command).pack(side="left", padx=px(2))
        self.stats = tk.Label(bar, text="", fg=CLR["fgdim"], font=(UI_FONT, 9))
        self.stats.pack(side="right", padx=px(8))
        frame = tk.Frame(box)
        frame.pack(fill="both", expand=True)
        self.box = tk.Text(
            frame, height=8, wrap="word", font=(MONO_FONT, 11), relief="sunken", bd=px(1), undo=True
        )
        sb = linked_scrollbar(frame, self.box)
        self.box.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        # Every change counts (typing, any paste, drag and drop, a loaded file),
        # not just key presses
        self.box.bind("<<Modified>>", self._modified)
        self.box.insert(
            "1.0",
            f"{PLACEHOLDER}…\n\n"
            "Tip: Use punctuation for natural pauses. "
            "Commas = short pause, full stops = longer pause.",
        )
        self.box.bind("<FocusIn>", self._clear_placeholder)

    def _clear_placeholder(self, _event: object) -> None:
        if self.box.get("1.0", "end-1c").startswith(PLACEHOLDER):
            self.box.delete("1.0", "end")

    def clear(self) -> None:
        self.box.delete("1.0", "end")
        self.update_stats()

    def paste(self) -> None:
        try:
            self.box.insert(tk.INSERT, self.box.clipboard_get())
            self.update_stats()
        except tk.TclError:
            logger.debug("paste: best-effort step failed", exc_info=True)

    def _load(self) -> None:
        p = dialogs.askopenfilename(
            filetypes=[(t("tts.text_files"), "*.txt *.srt *.md"), ("All", t("ducker.item_2"))]
        )
        if p:
            self.read(p)

    def read(self, p: str) -> None:
        """*p*'s text becomes the script."""
        if p:
            with open(p, encoding="utf-8", errors="replace") as f:
                self.box.delete("1.0", "end")
                self.box.insert("1.0", f.read())
            self.update_stats()

    def _modified(self, _event: tk.Event[tk.Misc] | None = None) -> None:
        if self.box.edit_modified():
            self.box.edit_modified(False)
            self.update_stats()

    def update_stats(self) -> None:
        content = self.text()
        words = len(content.split()) if content.strip() else 0
        dur_str = tts_core.reading_time(words, self._rate(), WORDS_PER_MINUTE_BASE)
        self.stats.config(
            text=t(
                "tts.chars_chars_words_words_dur_str",
                chars=len(content),
                words=words,
                dur_str=dur_str,
            )
        )

    def text(self) -> str:
        """What to say ("" while only the hint is there)."""
        text = self.box.get("1.0", "end-1c").strip()
        return "" if text.startswith(PLACEHOLDER) else text
