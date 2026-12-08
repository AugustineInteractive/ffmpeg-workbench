"""Webcam Studio: photos (a countdown, a burst, a strip) and trying the voice
changer on the microphone."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Any

from core import paths, tasks, ui
from core.i18n import t_or
from gui.pages.social.webcam.panels import PhotoPanel, SoundPanel
from gui.pages.social.webcam.takes import Output

if TYPE_CHECKING:
    from core.webcam.studio import Studio


class Shots:
    """*studio()* takes the pictures; the photo panel says how many, after how
    long, how and in what; *say(text)* shows the countdown under the preview,
    *flash()* flashes it, *log(text)* says what was saved."""

    def __init__(
        self,
        *,
        studio: Callable[[], Studio | None],
        photos: PhotoPanel,
        sound: SoundPanel,
        out: Output,
        show: tuple[Callable[[str], object], Callable[[], object], Callable[[str], object]],
    ) -> None:
        self._studio = studio
        self._photos = photos
        self._sound = sound
        self._out = out
        self._say, self._flash, self._log = show

    def photo(self) -> None:
        delay = int(self._photos.timer.get() or 0)
        if delay:
            self._countdown(delay)
        else:
            self._shoot(int(self._photos.burst.get()), [])

    def _countdown(self, left: int) -> None:
        if left <= 0:
            self._shoot(int(self._photos.burst.get()), [])
            return
        self._say(f"📷 {left}…")
        ui.after(1000, partial(self._countdown, left - 1))

    def _shoot(self, left: int, shots: list[Any]) -> None:
        from core.webcam import record

        studio = self._studio()
        image = studio.photo() if studio is not None else None
        if image is None:
            return
        shots.append(image)
        if self._photos.flash.get():
            self._flash()
        folder = os.path.dirname(self._out.row.path or self._out.suggest())
        stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        path = os.path.join(folder, f"photo_{stamp}_{len(shots)}{self._photos.ext()}")
        if record.save_photo(image, path, int(self._photos.quality.get())):
            self._log(t_or("webcam.photo_saved", "Saved {path}").format(path=path))
        if left > 1:
            ui.after(700, partial(self._shoot, left - 1, shots))
        elif self._photos.strip.get() and len(shots) > 1:
            strip = os.path.join(folder, f"photo_strip_{stamp}{self._photos.ext()}")
            if record.save_photo(record.photo_strip(shots), strip, int(self._photos.quality.get())):
                self._log(t_or("webcam.photo_saved", "Saved {path}").format(path=strip))

    def try_voice(self) -> None:
        from core.webcam import record

        mic = self._sound.mic_id()
        if not mic:
            return
        wav = os.path.join(paths.temp_dir("voice_"), "try.wav")
        grab, play = record.voice_test(mic, wav, self._sound.voice_filter())
        self._log(t_or("webcam.voice_listening", "Speak now - recording 5 seconds…"))

        def run() -> None:
            from core import proc

            proc.run(grab, timeout=20)
            proc.run(play, timeout=30)

        tasks.submit(run, name="VoiceTest")
