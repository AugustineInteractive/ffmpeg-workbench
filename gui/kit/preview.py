"""gui/kit/preview.py - a video's picture on a page (Tk's FramePreview).

The QML (``Wb.Preview { preview: page.parts.preview }``) draws the frames made
here (gui/kit/frameview.py):

* a still at any moment (``show(seconds)``): FFmpeg makes it, through the page's
  preview filter when it has one (``set_filter(vf)``) - so what's shown is what
  the render will make;
* playing: with no filter, the QML plays the file itself, with sound (Qt's own
  player); with a filter, FFmpeg streams the filtered frames here.

Requests are coalesced: dragging through a video asks for many frames, only the
newest is made.  ``make_frame(path, seconds, w, h) -> PNG`` replaces FFmpeg for
a page that changes frames in Python (Background Remover).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Property, QObject, QSize, QUrl, Signal, Slot
from PySide6.QtGui import QImage

from core import ffmpeg as ff
from core import proc as _proc
from core import tasks, ui
from core.i18n import t_or

logger = logging.getLogger("crossfader.gui")


class Preview(QObject):
    """One page's picture of a video (see the module's docstring)."""

    page_part = True  # the page's QML sees it as page.parts.<name>
    changed = Signal()
    frameShown = Signal(float)
    playEnded = Signal()

    def __init__(self, width: int = 640, height: int = 360) -> None:
        super().__init__()
        self._w, self._h = width, height
        self._path = ""
        self._duration = 0.0
        self._vf = ""
        self._keep_time = False
        self._at = 0.0
        self._shown_at: float | None = None
        self._message = t_or("preview.no_file", "No video loaded")
        self._lock = threading.Lock()
        self._wanted: float | None = None
        self._busy = False
        self._gen = 0
        self._play_gen = 0
        self._player: Any = None
        self._native = False  # the QML's own player is playing
        self._image: QImage | None = None
        self.make_frame: Callable[[str, float, int, int], bytes | None] | None = None
        self.on_play_end: Callable[[], None] | None = None
        self.after_draw: Callable[[], None] | None = None

    # ── what QML sets and reads ─────────────────────────────────────────────
    def _get_message(self) -> str:
        return self._message

    def _get_path(self) -> str:
        return self._path

    def _get_playing(self) -> bool:
        return self._player is not None or self._native

    def _get_filtered(self) -> bool:
        return bool(self._vf) or self.make_frame is not None

    def _get_duration(self) -> float:
        return self._duration

    def _get_at(self) -> float:
        return self._shown_at if self._shown_at is not None else self._at

    def _get_url(self) -> str:
        return QUrl.fromLocalFile(self._path).toString() if self._path else ""

    url = Property(str, _get_url, notify=changed)  # type: ignore[assignment]
    message = Property(str, _get_message, notify=changed)  # type: ignore[assignment]
    source = Property(str, _get_path, notify=changed)  # type: ignore[assignment]
    isPlaying = Property(bool, _get_playing, notify=changed)  # type: ignore[assignment]
    filtered = Property(bool, _get_filtered, notify=changed)  # type: ignore[assignment]
    length = Property(float, _get_duration, notify=changed)  # type: ignore[assignment]
    time = Property(float, _get_at, notify=changed)  # type: ignore[assignment]

    @Slot(int, int)
    def setViewSize(self, width: int, height: int) -> None:
        """The QML's size on screen (in pixels): frames are made to fit it."""
        width, height = max(32, int(width)), max(32, int(height))
        if abs(width - self._w) > 8 or abs(height - self._h) > 8:
            self._w, self._h = width, height
            if self._path and self._player is None and not self._native:
                self.refresh()

    @Slot(bool)
    def setNativePlaying(self, on: bool) -> None:
        """The QML's own player started or stopped."""
        self._native = on
        self.changed.emit()
        if not on and self.on_play_end is not None:
            self.on_play_end()

    @Slot(float)
    def nativeAt(self, seconds: float) -> None:
        """Where the QML's own player is (while it plays)."""
        self._at = self._shown_at = max(0.0, seconds)
        self.frameShown.emit(self._at)

    # ── the Python side (as FramePreview) ───────────────────────────────────
    @property
    def path(self) -> str | None:
        return self._path or None

    @property
    def position(self) -> float:
        return self._at

    @property
    def playing(self) -> bool:
        return self._get_playing()

    def load(self, path: str | None, duration: float | None = None, at: float = 0.0) -> None:
        """Show *path*'s frame at *at* seconds ("" / None: nothing)."""
        self.stop()
        self._gen += 1
        self._path = path or ""
        self._shown_at = None
        self._image = None
        if not self._path:
            self._duration = 0.0
            self._say(t_or("preview.no_file", "No video loaded"))
            return
        if duration is None:
            info = ff.try_probe(self._path)
            duration = info.duration if info else 0.0
            if info is not None and not info.has_video:
                self._say(t_or("preview.audio_only", "Audio file — no picture"))
                return
        self._duration = max(0.0, float(duration or 0.0))
        self._say(t_or("preview.loading", "Loading preview…"))
        self.show(at)

    @Slot(float)
    def show(self, at: float) -> None:
        """The frame at *at* seconds (the newest request wins)."""
        if not self._path:
            return
        if self._duration:
            at = max(0.0, min(float(at), max(0.0, self._duration - 0.04)))
        self._at = at
        with self._lock:
            self._wanted = at
            if self._busy:
                return
            self._busy = True
        tasks.submit(self._worker, name="Preview", pool="preview")

    def clear(self) -> None:
        self.load(None)

    @Slot()
    def refresh(self) -> None:
        """Make the frame on show again (its settings changed)."""
        self._gen += 1
        self.show(self._at)

    def set_filter(self, vf: str, keep_time: bool = False) -> None:
        """Frames through FFmpeg filter chain *vf* ("" = untouched); *keep_time* for
        filters that depend on the moment (subtitles)."""
        if (vf or "") == self._vf and keep_time == self._keep_time:
            return
        self._vf = vf or ""
        self._keep_time = keep_time
        self.changed.emit()
        if self._player is not None:
            self.play()
        elif self._path:
            self.refresh()

    @Slot()
    def play(self, seconds: float = 5.0, fps: int = 20, *, loop: bool = True) -> None:
        """Play from the moment on show through the filter (FFmpeg's frames), *seconds*
        at a time, again and again while *loop*, until :meth:`stop`."""
        self.stop()
        if not self._path:
            return
        info = ff.try_probe(self._path)
        if info is None or not info.has_video:
            return
        size = ff.fit_even(*info.require_video().display_size, self._w, self._h)
        at = self._at
        if self._duration:
            at = min(at, max(0.0, self._duration - 0.5))
        self._play_gen += 1
        gen, path, vf = self._play_gen, self._path, self._vf
        self._player = True
        self.changed.emit()
        tasks.start_service(
            lambda: self._stream(gen, path, at, size, (seconds, fps, loop), vf), name="LivePreview"
        )

    @Slot()
    def stop(self) -> None:
        self._play_gen += 1
        player, self._player = self._player, None
        if player is not None and player is not True:
            tasks.submit(lambda: _proc.kill_tree(player, grace=0.5), name="LivePreviewStop")
        if player is not None:
            self.changed.emit()

    def current_image(self) -> QImage | None:
        """The frame on show (for tests and pages that draw over it)."""
        return self._image

    # ── making frames ───────────────────────────────────────────────────────
    def _say(self, text: str) -> None:
        self._message = text
        self.changed.emit()

    def _worker(self) -> None:
        while True:
            with self._lock:
                at = self._wanted
                self._wanted = None
                if at is None:
                    self._busy = False
                    return
                gen, path, vf, keep, w, h = (
                    self._gen,
                    self._path,
                    self._vf,
                    self._keep_time,
                    self._w,
                    self._h,
                )
            png: bytes | None
            if self.make_frame is not None:
                try:
                    png = self.make_frame(path, at, w, h)
                except Exception:  # a preview must never take the page down
                    logger.warning("make_frame failed", exc_info=True)
                    png = None
            else:
                png = ff.grab_frame_png(path, at, width=w, height=h, vf=vf, keep_time=keep)
            ui.call_soon(self._apply_png, gen, at, png)

    def _apply_png(self, gen: int, at: float, png: bytes | None) -> None:
        if gen != self._gen:
            return
        image = QImage.fromData(png or b"")
        if png is None or image.isNull():
            self._say(t_or("preview.failed", "Could not decode a frame here"))
            return
        self._shown(image, at)

    def _stream(
        self,
        gen: int,
        path: str,
        at: float,
        size: tuple[int, int],
        timing: tuple[float, int, bool],
        vf: str,
    ) -> None:
        seconds, fps, loop = timing
        w, h = size
        frame_bytes = w * h * 3
        while gen == self._play_gen:
            cmd = ff.live_frames_cmd(path, at, size, seconds=seconds, fps=fps, vf=vf)
            child = _proc.spawn(cmd, stdout=_proc.PIPE, stderr=_proc.DEVNULL)
            if gen != self._play_gen:
                _proc.kill_tree(child, grace=0.5)
                return
            self._player = child
            stdout = child.stdout
            shown = 0
            while gen == self._play_gen and stdout is not None:
                buf = stdout.read(frame_bytes)
                if len(buf) < frame_bytes:
                    break
                shown += 1
                ui.call_soon(self._apply_raw, gen, buf, w, h, at)
            _proc.kill_tree(child, grace=0.5)
            if not loop or shown == 0:
                break
        if gen == self._play_gen:
            ui.call_soon(self._play_ended, gen)

    def _apply_raw(self, gen: int, buf: bytes, w: int, h: int, at: float) -> None:
        if gen != self._play_gen:
            return
        image = QImage(buf, w, h, w * 3, QImage.Format.Format_RGB888).copy()
        self._shown(image, at)

    def _play_ended(self, gen: int) -> None:
        if gen != self._play_gen:
            return
        self._player = None
        self.changed.emit()
        self.playEnded.emit()
        if self.on_play_end is not None:
            self.on_play_end()

    def _shown(self, image: QImage, at: float) -> None:
        self._image = image
        self._shown_at = at
        self._message = ""
        self.changed.emit()
        self.frameShown.emit(at)
        if self.after_draw is not None:
            self.after_draw()

    def size(self) -> QSize:
        return QSize(self._w, self._h)
