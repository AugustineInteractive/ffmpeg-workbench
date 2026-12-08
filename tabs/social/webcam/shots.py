"""Webcam Studio: photos (a countdown, a burst, a strip) and trying the voice
changer on the microphone."""

from __future__ import annotations

import os
import time
import tkinter as tk
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from core import paths, tasks
from core.i18n import t_or
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.kit.tktyped import draw_image
from tabs.kit.webcam_panels import OverlayPanel, PhotoPanel, SoundPanel
from tabs.social.webcam.takes import Output

if TYPE_CHECKING:
    from core.webcam.studio import Studio

PREVIEW = (640, 360)  # the live picture's size


class Shots:
    """*studio()* takes the pictures; the photo panel says how many, after how
    long, how and in what; the preview (*screen*) flashes."""

    def __init__(
        self,
        page: BaseTab,
        *,
        studio: Callable[[], Studio | None],
        photos: PhotoPanel,
        sound: SoundPanel,
        show: tuple[tk.Canvas, tk.Label],
        out: Output,
    ) -> None:
        self._page = page
        self._studio = studio
        self._photos = photos
        self._sound = sound
        self._screen, self._state_lbl = show
        self._out = out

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
        self._state_lbl.config(text=f"📷 {left}…")
        self._page.after(1000, lambda: self._countdown(left - 1))

    def _shoot(self, left: int, shots: list[Any]) -> None:
        from core.webcam import record

        studio = self._studio()
        image = studio.photo() if studio is not None else None
        if image is None:
            return
        shots.append(image)
        if self._photos.flash.get():
            self._screen.create_rectangle(
                0, 0, px(PREVIEW[0]), px(PREVIEW[1]), fill="#FFFFFF", outline=""
            )
        folder = os.path.dirname(self._out.row.path or self._out.suggest())
        stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        path = os.path.join(folder, f"photo_{stamp}_{len(shots)}{self._photos.ext()}")
        if record.save_photo(image, path, int(self._photos.quality.get())):
            self._page.log(
                self._out.console, t_or("webcam.photo_saved", "Saved {path}").format(path=path)
            )
        if left > 1:
            self._page.after(700, lambda: self._shoot(left - 1, shots))
        elif self._photos.strip.get() and len(shots) > 1:
            strip = os.path.join(folder, f"photo_strip_{stamp}{self._photos.ext()}")
            if record.save_photo(record.photo_strip(shots), strip, int(self._photos.quality.get())):
                self._page.log(
                    self._out.console, t_or("webcam.photo_saved", "Saved {path}").format(path=strip)
                )

    def try_voice(self) -> None:
        from core.webcam import record

        mic = self._sound.mic_id()
        if not mic:
            return
        wav = os.path.join(paths.temp_dir("voice_"), "try.wav")
        grab, play = record.voice_test(mic, wav, self._sound.voice_filter())
        self._page.log(
            self._out.console, t_or("webcam.voice_listening", "Speak now - recording 5 seconds…")
        )

        def run() -> None:
            from core import proc

            proc.run(grab, timeout=20)
            proc.run(play, timeout=30)

        tasks.submit(run, name="VoiceTest")


class LivePreview:
    """The studio's picture on *screen*, about 30 times a second, with what's on
    (frames per second, the time recording, a problem) under it, and the framing
    grid, the teleprompter and an outline round the layer *outlined()* (its key)
    drawn on it (never recorded).  *recording()* says (recording, since when)."""

    def __init__(
        self,
        page: tk.Misc,
        studio: Callable[[], Studio | None],
        show: tuple[tk.Canvas, tk.Label],
        overlays: OverlayPanel,
        recording: Callable[[], tuple[bool, float]],
    ) -> None:
        self._page = page
        self._studio = studio
        self._screen, self._state_lbl = show
        self._overlays = overlays
        self._recording = recording
        self.photo: tk.PhotoImage | None = None
        self.outlined: Callable[[], int | None] = lambda: None
        self._seen = -1
        self._prompter_y = 0.0

    def poll(self) -> None:
        studio = self._studio()
        if studio is None or not studio.running or not self._page.winfo_exists():
            return
        data, n = studio.preview()
        if data and n != self._seen:
            self._seen = n
            try:
                self.photo = tk.PhotoImage(master=self._page, data=data, format="ppm")
            except tk.TclError:
                self.photo = None
            if self.photo is not None:
                self._screen.delete("all")
                draw_image(self._screen, px(PREVIEW[0]) // 2, px(PREVIEW[1]) // 2, self.photo)
                self._outline(studio)
                self._extras()
        self._status(studio)
        self._page.after(33, self.poll)

    def _status(self, studio: Studio) -> None:
        bits = [f"{studio.fps_seen:.0f} fps"]
        recording, started = self._recording()
        if recording or studio.instant is not None:
            secs = time.monotonic() - started
            bits.insert(0, f"● {int(secs // 60)}:{int(secs % 60):02d}")
        problems = studio.errors()
        if problems:
            bits.append(problems[0][:70])
        self._state_lbl.config(text="   ".join(bits))

    def shown_area(self, picture: tuple[int, int]) -> tuple[float, float, float, float]:
        """Where the picture shows on the screen: (left, top, width, height);
        *picture* is its size when none has been shown yet."""
        from core.webcam.stack import fitted

        w, h = picture
        if self.photo is not None:
            w, h = self.photo.width(), self.photo.height()
        return fitted(px(PREVIEW[0]), px(PREVIEW[1]), w, h)

    def to_picture(self, x: int, y: int, picture: tuple[int, int]) -> tuple[float, float]:
        """A point on the screen as shares of the picture across and down."""
        left, top, w, h = self.shown_area(picture)
        return (x - left) / max(1.0, w), (y - top) / max(1.0, h)

    def _outline(self, studio: Studio) -> None:
        """A line round the chosen layer (where it was last drawn)."""
        key = self.outlined()
        box = studio.boxes().get(key) if key is not None else None
        if box is None or self.photo is None:
            return
        left, top, w, h = self.shown_area((1, 1))
        x0, y0 = left + box[0] * w, top + box[1] * h
        x1, y1 = left + box[2] * w, top + box[3] * h
        inset = px(1)
        coords = (
            max(left, x0) + inset,
            max(top, y0) + inset,
            min(left + w, x1) - inset,
            min(top + h, y1) - inset,
        )
        self._screen.create_rectangle(*coords, outline="#000000", width=px(4))
        self._screen.create_rectangle(*coords, outline=CLR["accent"], width=px(2))

    def _extras(self) -> None:
        """The framing grid and the teleprompter: on the preview, never recorded."""
        w, h = px(PREVIEW[0]), px(PREVIEW[1])
        if self._overlays.grid_on.get():
            for k in (1, 2):
                self._screen.create_line(w * k / 3, 0, w * k / 3, h, fill="#FFFFFF", dash=(2, 4))
                self._screen.create_line(0, h * k / 3, w, h * k / 3, fill="#FFFFFF", dash=(2, 4))
        script = self._overlays.script()
        if self._overlays.prompter_on.get() and script:
            self._prompter_y -= float(self._overlays.prompter_speed.get()) * px(1)
            height = px(30) * (1 + script.count("\n") + len(script) // 45)
            if self._prompter_y < -height:
                self._prompter_y = float(h)
            self._screen.create_rectangle(
                0, 0, w, h * 0.4, fill="#000000", stipple="gray50", outline=""
            )
            self._screen.create_text(
                w / 2,
                self._prompter_y,
                text=script,
                fill="#FFFFFF",
                width=w - px(40),
                font=(UI_FONT, 15, "bold"),
                anchor="n",
            )
