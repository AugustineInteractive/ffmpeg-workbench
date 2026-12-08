"""TTS Voice-Over: the script (typed, pasted or read from a file, with its counts
and how long it takes to say) and the player for the speech made last."""

from __future__ import annotations

import os
import time
from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ffmpeg as ff
from core import proc as _proc
from core import tts as tts_core
from core import ui
from core.i18n import t
from gui.kit import dialogs
from gui.pages.audio.tts.shared import WORDS_PER_MINUTE_BASE

#: the hint shown while the box is empty (never spoken)
PLACEHOLDER = (
    "Type or paste your script here…\n\n"
    "Tip: Use punctuation for natural pauses. Commas = short pause, full stops = longer pause."
)


class ScriptBox(QObject):
    """What to say.  *rate* is the speed slider's offset (percent), for the time estimate."""

    page_part = True
    changed = Signal()

    def __init__(self, rate: Callable[[], int]) -> None:
        super().__init__()
        self._rate = rate
        self._text = ""

    def text(self) -> str:
        return self._text.strip()

    def set_text(self, text: str) -> None:
        if text != self._text:
            self._text = text
            self.changed.emit()

    def read(self, p: str) -> None:
        """*p*'s text becomes the script."""
        if p:
            with open(p, encoding="utf-8", errors="replace") as f:
                self.set_text(f.read())

    @Slot()
    def load(self) -> None:
        self.read(dialogs.ask_open("text", title=t("tts.text_files")))

    @Slot()
    def clear(self) -> None:
        self.set_text("")

    def stats(self) -> str:
        content = self.text()
        words = len(content.split()) if content else 0
        dur_str = tts_core.reading_time(words, self._rate(), WORDS_PER_MINUTE_BASE)
        return t(
            "tts.chars_chars_words_words_dur_str", chars=len(content), words=words, dur_str=dur_str
        )

    def _g_text(self) -> str:
        return self._text

    def _g_stats(self) -> str:
        return self.stats()

    def _g_hint(self) -> str:
        return PLACEHOLDER

    content = Property(str, _g_text, set_text, notify=changed)  # type: ignore[assignment]
    counts = Property(str, _g_stats, notify=changed)  # type: ignore[assignment]
    placeholder = Property(str, _g_hint, constant=True)  # type: ignore[assignment]


class Player(QObject):
    """Play / Stop the speech made last (FFmpeg's player with no window), the time played."""

    page_part = True
    changed = Signal()

    def __init__(self, say: Callable[[str], object]) -> None:
        super().__init__()
        self._say = say
        self.proc: _proc.Popen[bytes] | None = None
        self.path = ""
        self._timer = ""
        self._started = 0.0
        self._clock = "--:--"

    def load(self, path: str) -> None:
        """*path* ready to play."""
        self.stop()
        self.path = path
        self._clock = "00:00"
        self.changed.emit()

    @Slot()
    def play(self) -> None:
        if not self.path or not os.path.exists(self.path):
            return
        self.stop()
        try:
            self.proc = _proc.spawn(ff.listen_cmd(self.path))
        except _proc.ProcessError as e:
            self._say(t("tts.warn_ffplay_failed_e", e=e))
            return
        self._started = time.monotonic()
        self._tick()

    @Slot()
    def stop(self) -> None:
        """Stop playing; the clock goes back to the start."""
        if self.proc:
            _proc.kill_tree(self.proc)
            self.proc = None
        if self._timer:
            ui.after_cancel(self._timer)
            self._timer = ""
        self._clock = "00:00" if self.path else "--:--"
        self.changed.emit()

    def _tick(self) -> None:
        if self.proc and self.proc.poll() is None:
            m, s = divmod(int(time.monotonic() - self._started), 60)
            self._clock = f"{m:02d}:{s:02d}"
            self.changed.emit()
            self._timer = ui.after(1000, self._tick)
        else:
            self._timer = ""
            self.stop()

    def _g_playing(self) -> bool:
        return self.proc is not None

    def _g_clock(self) -> str:
        return self._clock

    def _g_name(self) -> str:
        return os.path.basename(self.path) if self.path else t("tts.no_audio_yet")

    def _g_ready(self) -> bool:
        return bool(self.path)

    playing = Property(bool, _g_playing, notify=changed)  # type: ignore[assignment]
    clock = Property(str, _g_clock, notify=changed)  # type: ignore[assignment]
    fileName = Property(str, _g_name, notify=changed)  # type: ignore[assignment]
    ready = Property(bool, _g_ready, notify=changed)  # type: ignore[assignment]
