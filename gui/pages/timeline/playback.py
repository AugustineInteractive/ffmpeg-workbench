"""Timeline Editor: watching - the frame at the playhead (the timeline rendered
there, by the same code as the export), and playing the project live with the
playhead moving along, with its sound (sound.py).

QML draws the frames with ``FrameView { preview: page.parts.player }``."""

from __future__ import annotations

import os
import threading
from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtGui import QImage

from core import ffmpeg as ff
from core import proc as _proc
from core import tasks, ui
from core import timeline as tl
from core.i18n import t_or
from gui.pages.timeline.sound import LiveSound
from gui.pages.timeline.tracks import Tracks


class Playback(QObject):
    """The preview screen and its Play button, for *project()* on *tracks*."""

    page_part = True
    frameShown = Signal(float)
    changed = Signal()

    def __init__(self, project: Callable[[], tl.Project], tracks: Tracks) -> None:
        super().__init__()
        self._project = project
        self.tracks = tracks
        self.folder = ""
        self.size = (640, 360)  # the screen's size, in pixels (from the QML)
        #: True while starting, then the player's process
        self.player: bool | _proc.Popen[bytes] | None = None
        self.sound = LiveSound()
        self._play_gen = 0
        self._frame_job: str | None = None
        self._lock = threading.Lock()
        self._wanted: tuple[list[str] | None, float] | None = None
        self._busy = False
        self.image: QImage | None = None
        self._message = t_or("timeline.nothing_yet", "Put some clips on the timeline first.")

    # ── what QML reads ───────────────────────────────────────────────────────
    def current_image(self) -> QImage | None:
        return self.image

    def _g_playing(self) -> bool:
        return self.player is not None

    def _g_message(self) -> str:
        return self._message

    isPlaying = Property(bool, _g_playing, notify=changed)  # type: ignore[assignment]
    message = Property(str, _g_message, notify=changed)  # type: ignore[assignment]

    @Slot(int, int)
    def setViewSize(self, width: int, height: int) -> None:
        size = (max(64, int(width)), max(36, int(height)))
        if abs(size[0] - self.size[0]) > 8 or abs(size[1] - self.size[1]) > 8:
            self.size = size
            self.schedule_frame()

    # ── a frame at the playhead ──────────────────────────────────────────────
    def work_folder(self) -> str:
        if not self.folder or not os.path.isdir(self.folder):
            from core.paths import temp_dir

            self.folder = temp_dir("timeline_")
        return self.folder

    def preview_cmd(self, at: float, seconds: float = 0.05, live: bool = False) -> list[str] | None:
        """FFmpeg showing the project from *at*: one PNG, or raw frames played live."""
        return tl.preview_cmd(
            self._project(), at, self.size, self.work_folder(), seconds=seconds, live=live
        )

    def schedule_frame(self) -> None:
        if self.player is not None:
            return
        if self._frame_job is not None:
            ui.after_cancel(self._frame_job)
        self._frame_job = ui.after(150, self._grab_frame)

    def _grab_frame(self) -> None:
        self._frame_job = None
        if self._project().duration <= 0:
            self.image = None
            self._say(t_or("timeline.nothing_yet", "Put some clips on the timeline first."))
            self.frameShown.emit(0.0)
            return
        at = self.tracks.playhead
        with self._lock:
            self._wanted = (self.preview_cmd(at), at)
            if self._busy:
                return
            self._busy = True
        tasks.submit(self._frames, pool="preview", name="TimelineFrame")

    def _frames(self) -> None:
        """Worker: the newest frame asked for, until none is waiting."""
        while True:
            with self._lock:
                wanted, self._wanted = self._wanted, None
                if wanted is None:
                    self._busy = False
                    return
            cmd, at = wanted
            png = b""
            if cmd is not None:
                r = _proc.run(cmd, timeout=60, text=False)
                png = r.stdout if r.returncode == 0 else b""
            ui.call_soon(self._show_png, png, at)

    def _show_png(self, png: bytes, at: float) -> None:
        image = QImage.fromData(png) if png else QImage()
        if image.isNull() or self.player is not None:
            if not png:
                self._say(t_or("preview.failed", "Could not decode a frame here"))
            return
        self._put(image, at)

    def _put(self, image: QImage, at: float) -> None:
        self.image = image
        if self._message:
            self._say("")
        self.frameShown.emit(at)

    def _say(self, text: str) -> None:
        self._message = text
        self.changed.emit()

    # ── playing ──────────────────────────────────────────────────────────────
    @Slot()
    def toggle(self) -> None:
        if self.player is not None:
            self.stop()
        else:
            self.play()

    @Slot()
    def play(self) -> None:
        """Play from the playhead, live, moving the playhead along."""
        project = self._project()
        start = self.tracks.playhead
        if start >= project.duration - 0.05:
            start = 0.0
        seconds = max(0.1, project.duration - start)
        cmd = self.preview_cmd(start, seconds=seconds, live=True)
        if cmd is None:
            return
        w, h = ff.fit_even(project.width, project.height, *self.size)
        self._play_gen += 1
        gen = self._play_gen
        self.player = True
        self.changed.emit()
        self.sound.start(tl.live_sound_cmd(project, start, seconds))
        fps = project.fps
        tasks.start_service(
            lambda: self._stream(gen, cmd, (w, h), (start, fps)), name="TimelinePlay"
        )

    def _stream(
        self, gen: int, cmd: list[str], size: tuple[int, int], timing: tuple[float, float]
    ) -> None:
        """Worker thread: the player's frames onto the screen as they come."""
        w, h = size
        start, fps = timing
        frame = w * h * 3
        proc = _proc.spawn(cmd, stdout=_proc.PIPE, stderr=_proc.DEVNULL)
        if gen == self._play_gen:
            self.player = proc
        n = 0
        while gen == self._play_gen and proc.stdout is not None:
            buf = proc.stdout.read(frame)
            if len(buf) < frame:
                break
            n += 1
            ui.call_soon(self._live_frame, gen, buf, (w, h), start + n / fps)
        _proc.kill_tree(proc, grace=0.5)
        if gen == self._play_gen:
            ui.call_soon(self._play_ended, gen)

    def _live_frame(self, gen: int, buf: bytes, size: tuple[int, int], at: float) -> None:
        if gen != self._play_gen:
            return
        w, h = size
        self._put(QImage(buf, w, h, w * 3, QImage.Format.Format_RGB888).copy(), at)
        self.tracks.set_playhead(at)

    def _play_ended(self, gen: int) -> None:
        if gen == self._play_gen:
            self.player = None
            self.changed.emit()

    @Slot()
    def stop(self) -> None:
        self._play_gen += 1
        player, self.player = self.player, None
        self.sound.stop()
        if isinstance(player, _proc.Popen):
            proc: _proc.Popen[bytes] = player
            tasks.submit(lambda: _proc.kill_tree(proc, grace=0.5), name="TimelineStop")
        if player is not None:
            self.changed.emit()
            self.schedule_frame()
