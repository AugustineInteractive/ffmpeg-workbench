"""Webcam Studio's live pictures in the Qt window: the studio's preview (and,
in reaction mode, the video being reacted to and the small self-view) drawn
by a FrameView as fast as the studio makes them.

A thread of its own waits for each new picture and turns it into an image;
the window's thread only swaps the image in and asks for a redraw (the newest
wins: when the window is busy, older pictures are dropped, never queued), and
the drawing itself happens on Qt's render thread."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import TYPE_CHECKING

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtGui import QImage

from core import tasks, ui
from core.webcam import stack as st

if TYPE_CHECKING:
    from core.webcam.studio import Image, Studio

#: the biggest preview made (the studio makes it at the view's size, up to this)
LARGEST = (1920, 1080)


def image_of_ppm(data: bytes) -> QImage | None:
    """A QImage of PPM bytes as the studio makes them ("P6 w h 255 " + RGB)."""
    head = data[:40].split(b" ", 4)
    if len(head) < 5 or head[0] != b"P6":
        return None
    w, h = int(head[1]), int(head[2])
    start = len(b" ".join(head[:4])) + 1
    pixels = data[start : start + w * h * 3]
    if len(pixels) < w * h * 3:
        return None
    return QImage(pixels, w, h, w * 3, QImage.Format.Format_RGB888).copy()


def image_of_bgr(frame: Image | None) -> QImage | None:
    """A QImage of an OpenCV picture (BGR), or None."""
    if frame is None or frame.ndim != 3:
        return None
    h, w = frame.shape[:2]
    data = frame.tobytes() if not frame.flags["C_CONTIGUOUS"] else bytes(frame.data)
    return QImage(data, w, h, w * 3, QImage.Format.Format_BGR888).copy()


class FrameFeed(QObject):
    """Pictures for a FrameView (``FrameView { preview: page.parts.live }``):
    :meth:`offer` from any thread; the newest is shown."""

    page_part = True
    frameShown = Signal(float)

    def __init__(self) -> None:
        super().__init__()
        self._image: QImage | None = None
        self._next: QImage | None = None
        self._lock = threading.Lock()
        self._posted = False
        self.shown = 0  # pictures shown so far (for tests)

    def current_image(self) -> QImage | None:
        return self._image

    def offer(self, image: QImage) -> None:
        """A new picture (any thread): it replaces one not shown yet."""
        with self._lock:
            self._next = image
            if self._posted:
                return
            self._posted = True
        ui.call_soon(self._take)

    def _take(self) -> None:
        with self._lock:
            image, self._next, self._posted = self._next, None, False
        if image is not None:
            self._image = image
            self.shown += 1
            self.after_shown()
            self.frameShown.emit(0.0)

    def after_shown(self) -> None:
        """A picture was swapped in (override)."""

    def clear(self) -> None:
        self._image = None
        self.frameShown.emit(0.0)


class Feeder:
    """A thread calling *grab()* about *fps* times a second while running: each
    picture it returns (not None) is offered to its feed."""

    def __init__(self, name: str) -> None:
        self._name = name
        self._gen = 0

    def start(self, grab: Callable[[], QImage | None], feed: FrameFeed, fps: float = 60) -> None:
        self._gen += 1
        gen = self._gen

        def run() -> None:
            while gen == self._gen:
                tick = time.monotonic()
                try:
                    image = grab()
                except Exception:  # noqa: BLE001 - a bad picture must not end the preview
                    image = None
                if image is not None and gen == self._gen:
                    feed.offer(image)
                time.sleep(max(0.002, 1 / fps - (time.monotonic() - tick)))

        tasks.start_service(run, name=self._name)

    def stop(self) -> None:
        self._gen += 1

    @property
    def running_gen(self) -> int:
        return self._gen


class LiveFeed(FrameFeed):
    """The studio's preview, with what's on (frames per second, the time
    recording, a problem) and where the chosen layer is (``outline``: left,
    top, right, bottom as shares of the picture; [] for none)."""

    statusChanged = Signal()
    flashed = Signal()

    def __init__(
        self,
        studio: Callable[[], Studio | None],
        outlined: Callable[[], int | None],
        recording: Callable[[], tuple[bool, float]],
    ) -> None:
        super().__init__()
        self._studio = studio
        self._outlined = outlined
        self._recording = recording
        self._feeder = Feeder("WebcamPreview")
        self._seen = -1
        self._status = ""
        self._outline: list[float] = []
        self._view = (640, 360)
        self._status_job = ""

    # what the QML shows ────────────────────────────────────────────────────
    def _g_status(self) -> str:
        return self._status

    def _g_outline(self) -> list[float]:
        return list(self._outline)

    def _g_aspect(self) -> float:
        image = self._image
        return image.width() / max(1, image.height()) if image is not None else 16 / 9

    status = Property(str, _g_status, notify=statusChanged)  # type: ignore[assignment]
    outline = Property("QVariantList", _g_outline, notify=statusChanged)  # type: ignore[assignment]
    aspect = Property(float, _g_aspect, notify=statusChanged)  # type: ignore[assignment]

    def say(self, text: str) -> None:
        self._status = text
        self.statusChanged.emit()

    @Slot(int, int)
    def setViewSize(self, width: int, height: int) -> None:
        """The preview's size on screen (pixels): the studio makes pictures that size."""
        self._view = (min(LARGEST[0], max(160, width)), min(LARGEST[1], max(90, height)))
        studio = self._studio()
        if studio is not None:
            studio.preview_size = self._view

    # running ───────────────────────────────────────────────────────────────
    def start(self) -> None:
        studio = self._studio()
        if studio is None:
            return
        studio.preview_size = self._view
        self._seen = -1
        self._feeder.start(self._grab, self)
        self._tick_status()

    def stop(self) -> None:
        self._feeder.stop()
        ui.after_cancel(self._status_job)

    def _grab(self) -> QImage | None:
        studio = self._studio()
        if studio is None:
            return None
        data, n = studio.preview()
        if not data or n == self._seen:
            return None
        self._seen = n
        return image_of_ppm(data)

    def after_shown(self) -> None:
        box = self._box()
        if box != self._outline:
            self._outline = box
            self.statusChanged.emit()

    def _box(self) -> list[float]:
        studio = self._studio()
        key = self._outlined()
        box = studio.boxes().get(key) if studio is not None and key is not None else None
        return [float(v) for v in box] if box is not None else []

    def _tick_status(self) -> None:
        studio = self._studio()
        if studio is None or not studio.running:
            return
        bits = [f"{studio.fps_seen:.0f} fps"]
        recording, started = self._recording()
        if recording or studio.instant is not None:
            secs = time.monotonic() - started
            bits.insert(0, f"● {int(secs // 60)}:{int(secs % 60):02d}")
        problems = studio.errors()
        if problems:
            bits.append(problems[0][:70])
        self.say("   ".join(bits))
        self._status_job = ui.after(250, self._tick_status)

    # where a click lands ───────────────────────────────────────────────────
    def shown_area(
        self, view: tuple[int, int], picture: tuple[int, int]
    ) -> tuple[float, float, float, float]:
        """Where the picture shows in a *view* (w, h): (left, top, width, height);
        *picture* is its size when none has been shown yet."""
        w, h = picture
        if self._image is not None:
            w, h = self._image.width(), self._image.height()
        return st.fitted(view[0], view[1], w, h)

    def to_picture(
        self, x: float, y: float, view: tuple[int, int], picture: tuple[int, int]
    ) -> tuple[float, float]:
        """A point on the view as shares of the picture across and down."""
        left, top, w, h = self.shown_area(view, picture)
        return (x - left) / max(1.0, w), (y - top) / max(1.0, h)


class ReactionFeeds(QObject):
    """Reaction mode's two pictures: the video reacted to (``video``) and the
    small self-view (``me``), while the reaction window is ``open``."""

    page_part = True
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.video_feed = FrameFeed()
        self.me_feed = FrameFeed()
        self._feeders = (Feeder("ReactionVideo"), Feeder("ReactionMe"))
        self._on_close: Callable[[], object] | None = None
        self._open = False

    def _g_video(self) -> QObject:
        return self.video_feed

    def _g_me(self) -> QObject:
        return self.me_feed

    def _g_open(self) -> bool:
        return self._open

    video = Property(QObject, _g_video, constant=True)  # type: ignore[assignment]
    me = Property(QObject, _g_me, constant=True)  # type: ignore[assignment]
    isOpen = Property(bool, _g_open, notify=changed)  # type: ignore[assignment]

    @property
    def open(self) -> bool:
        return self._open

    def begin(
        self,
        video: Callable[[], QImage | None],
        me: Callable[[], QImage | None],
        on_close: Callable[[], object],
    ) -> None:
        """Show *video()*'s pictures full screen and *me()*'s small, until :meth:`close`."""
        self._on_close = on_close
        self.video_feed.clear()
        self.me_feed.clear()
        self._open = True
        self._feeders[0].start(video, self.video_feed)
        self._feeders[1].start(me, self.me_feed, fps=30)
        self.changed.emit()

    @Slot()
    def close(self) -> None:
        """Esc, or the video ended: the window goes, the recording stops."""
        if not self._open:
            return
        self._open = False
        for feeder in self._feeders:
            feeder.stop()
        self.changed.emit()
        if self._on_close is not None:
            self._on_close()
