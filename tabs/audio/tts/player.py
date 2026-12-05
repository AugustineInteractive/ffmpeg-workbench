"""TTS Voice-Over: the preview player - plays the speech made last, in the page
(FFmpeg's player with no window)."""

from __future__ import annotations

import contextlib
import os
import time
import tkinter as tk
from collections.abc import Callable

from core import ffmpeg as ff
from core import proc as _proc
from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT

#: a line in the page's log
Say = Callable[[str], object]


class Player:
    """Play / Stop, the time played and the file's name."""

    def __init__(self, parent: tk.Misc, say: Say) -> None:
        self._say = say
        box = tk.LabelFrame(
            parent, text=f"  {t('tts.preview_player_section')}  ", padx=px(12), pady=px(6)
        )
        box.pack(fill="x", padx=px(16), pady=px(0, 6))
        bar = tk.Frame(box)
        bar.pack(fill="x")
        self.btn_play = self._button(bar, t("tts.play_button"), "#1B5E20", self.play)
        self.btn_stop = self._button(bar, t("tts.stop_button"), "#B71C1C", self.stop)
        self._time = tk.Label(bar, text="--:--", fg=CLR["accent"], font=(MONO_FONT, 10), width=6)
        self._time.pack(side="left", padx=px(8))
        self._file = tk.Label(
            bar, text=t("tts.no_audio_yet"), fg=CLR["fgdim"], font=(UI_FONT, 9), anchor="w"
        )
        self._file.pack(side="left", padx=px(4), fill="x", expand=True)
        self.proc: _proc.Popen[bytes] | None = None  # the player
        self.path = ""  # the audio loaded
        self._timer: str | None = None  # after() id for the clock
        self._started = 0.0

    @staticmethod
    def _button(bar: tk.Misc, text: str, bg: str, command: Callable[[], object]) -> tk.Button:
        b = tk.Button(
            bar,
            text=text,
            bg=bg,
            fg="white",
            width=10,
            font=(UI_FONT, 10),
            state="disabled",
            command=command,
        )
        b.pack(side="left", padx=px(4))
        return b

    def load(self, path: str) -> None:
        """*path* ready to play."""
        self.stop()
        self.path = path
        self._file.config(text=os.path.basename(path))
        self.btn_play.config(state="normal")
        self.btn_stop.config(state="disabled")
        self._time.config(text="00:00")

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
        self.btn_play.config(state="disabled")
        self.btn_stop.config(state="normal")
        self._tick()

    def stop(self) -> None:
        """Stop playing; the clock goes back to the start."""
        if self.proc:
            _proc.kill_tree(self.proc)
            self.proc = None
        if self._timer:
            with contextlib.suppress(tk.TclError):
                self._time.after_cancel(self._timer)
            self._timer = None
        self._time.config(text="00:00")
        if self.path:
            self.btn_play.config(state="normal")
        self.btn_stop.config(state="disabled")

    def _tick(self) -> None:
        """The time played, every second (stopped when the player ends)."""
        if self.proc and self.proc.poll() is None:
            m, s = divmod(int(time.monotonic() - self._started), 60)
            self._time.config(text=f"{m:02d}:{s:02d}")
            self._timer = self._time.after(1000, self._tick)
        else:
            self.stop()
