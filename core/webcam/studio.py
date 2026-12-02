"""
core/webcam/studio.py - Webcam Studio running: the layers' sources open, the
picture composed again and again in a background loop, the newest one kept
for the page to show (as PPM bytes, ready for Tk), and recordings fed.

The page hands over a new :class:`~core.webcam.compose.Scene` whenever a
setting changes; sources only restart when their own settings change.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable

import numpy as np
import numpy.typing as npt

from core import tasks
from core.vision import cv2
from core.webcam import compose, record, sources

Image = npt.NDArray[np.uint8]


class Studio:
    def __init__(self, preview_size: tuple[int, int] = (640, 360)) -> None:
        self.scene = compose.Scene()
        self.preview_size = preview_size
        self.mirror_preview = False  # show the picture mirrored (only the preview)
        self._sources: list[sources.Source | None] = []
        self._comp = compose.Compositor(live=True)
        self._lock = threading.Lock()
        self._running = threading.Event()
        self._last: Image | None = None
        self._ppm: bytes = b""
        self._count = 0
        self.fps_seen = 0.0
        self.instant: record.InstantRecorder | None = None
        self.on_video_end: Callable[[], object] | None = None  # a video layer stopped (no loop)
        self.error = ""

    # ── settings ─────────────────────────────────────────────────────────────

    def set_scene(self, scene: compose.Scene) -> None:
        """Use *scene*; restart only the sources whose settings changed (and
        open sources only while the studio is running)."""
        old, self.scene = self.scene, scene
        if self._running.is_set():
            self._sync(old)

    def _sync(self, old: compose.Scene | None) -> None:
        """Open, keep or close each layer's source to match the scene."""
        scene = self.scene
        with self._lock:
            while len(self._sources) < len(scene.layers):
                self._sources.append(None)
            for i, layer in enumerate(scene.layers):
                before = old.layers[i].source if old is not None and i < len(old.layers) else None
                current = self._sources[i]
                if current is not None and (not layer.visible or before != layer.source):
                    current.stop()
                    self._sources[i] = current = None
                if layer.visible and current is None and _ready(layer.source):
                    self._sources[i] = sources.Source(layer.source).start()
            for extra in self._sources[len(scene.layers) :]:
                if extra is not None:
                    extra.stop()
            del self._sources[len(scene.layers) :]

    def source(self, i: int) -> sources.Source | None:
        with self._lock:
            return self._sources[i] if i < len(self._sources) else None

    def errors(self) -> list[str]:
        with self._lock:
            return [s.error for s in self._sources if s is not None and s.error]

    # ── running ──────────────────────────────────────────────────────────────

    def start(self) -> None:
        if not self._running.is_set():
            self._running.set()
            self._sync(None)
            tasks.start_service(self._loop, name="WebcamStudio")

    def stop(self) -> None:
        self._running.clear()
        with self._lock:
            for s in self._sources:
                if s is not None:
                    s.stop()
            self._sources = [None] * len(self._sources)

    @property
    def running(self) -> bool:
        return self._running.is_set()

    def _loop(self) -> None:
        start = time.monotonic()
        seen: list[float] = []
        while self._running.is_set():
            tick = time.monotonic()
            scene = self.scene
            with self._lock:
                inputs = [s.latest()[0] if s is not None else None for s in self._sources]
                ended = any(s is not None and s.ended for s in self._sources)
            # the preview is made at preview size (a quarter of the work); full
            # size only while an instant recording saves what is made
            shown = scene if self.instant is not None else self._preview_scene(scene)
            try:
                image = self._comp.compose(shown, inputs, tick - start)
            except Exception as exc:  # noqa: BLE001 - one bad frame must not stop the camera
                self.error = str(exc)
                time.sleep(0.05)
                continue
            self._publish(image)
            if self.instant is not None:
                self.instant.frame(image)
            if ended and self.on_video_end is not None:
                callback, self.on_video_end = self.on_video_end, None
                callback()
            seen = [*seen[-30:], time.monotonic()]
            if len(seen) > 2:
                self.fps_seen = (len(seen) - 1) / max(1e-3, seen[-1] - seen[0])
            wait = 1 / max(1, scene.fps) - (time.monotonic() - tick)
            if wait > 0:
                time.sleep(wait)

    def _preview_scene(self, scene: compose.Scene) -> compose.Scene:
        """*scene* at the preview's size (every place and size in it is relative)."""
        pw, ph = self.preview_size
        k = min(1.0, pw / scene.width, ph / scene.height)
        if k >= 1.0:
            return scene
        w, h = max(2, round(scene.width * k) // 2 * 2), max(2, round(scene.height * k) // 2 * 2)
        return compose.replace_in(scene, width=w, height=h)

    def _publish(self, image: Image) -> None:
        cv = cv2()
        h, w = image.shape[:2]
        pw, ph = self.preview_size
        k = min(pw / w, ph / h)
        small = cv.resize(
            image, (max(1, round(w * k)), max(1, round(h * k))), interpolation=cv.INTER_AREA
        )
        if self.mirror_preview:
            small = cv.flip(small, 1)
        rgb = cv.cvtColor(small, cv.COLOR_BGR2RGB)
        header = f"P6 {rgb.shape[1]} {rgb.shape[0]} 255 ".encode("ascii")
        ppm = header + np.ascontiguousarray(rgb).tobytes()
        with self._lock:
            self._last = image
            self._ppm = ppm
            self._count += 1

    def preview(self) -> tuple[bytes, int]:
        """The newest preview (PPM bytes) and its number."""
        with self._lock:
            return self._ppm, self._count

    def photo(self) -> Image | None:
        """A full-size picture of this moment (made now: the preview is smaller)."""
        with self._lock:
            inputs = [s.latest()[0] if s is not None else None for s in self._sources]
        if not any(i is not None for i in inputs):
            return None
        return compose.Compositor(live=False).compose(self.scene, inputs, 0.0)

    def preview_image(self) -> Image | None:
        """The newest preview picture (as shown)."""
        with self._lock:
            return None if self._last is None else self._last.copy()

    # ── recording ────────────────────────────────────────────────────────────

    def record_take(self, folder: str, mic: str) -> record.TakeRecorder:
        os.makedirs(folder, exist_ok=True)
        with self._lock:
            layers = list(self._sources)
        take = record.TakeRecorder(folder, layers, mic)
        take.begin()
        return take

    def record_instant(
        self, folder: str, mic: str, encode: record.frames.Output
    ) -> record.InstantRecorder:
        os.makedirs(folder, exist_ok=True)
        rec = record.InstantRecorder(folder, self.scene, mic, encode)
        rec.begin()
        self.instant = rec
        return rec

    def stop_instant(self) -> tuple[str, str, float] | None:
        rec, self.instant = self.instant, None
        return rec.finish() if rec is not None else None

    def video_segments(self, start: float, end: float) -> list[record.Segment]:
        """What the video layers played between two monotonic times."""
        with self._lock:
            srcs = [s for s in self._sources if s is not None and s.spec.kind == "video"]
        return [seg for s in srcs for seg in record.played_segments(s, start, end)]


def _ready(spec: sources.Spec) -> bool:
    if spec.kind == "camera":
        return spec.camera is not None
    return bool(spec.paths)


def ppm(image: Image | None, size: tuple[int, int]) -> bytes:
    """*image* fitted in *size* as PPM bytes (what Tk shows), b"" for none."""
    if image is None:
        return b""
    cv = cv2()
    h, w = image.shape[:2]
    k = min(size[0] / w, size[1] / h)
    small = cv.resize(
        image, (max(1, round(w * k)), max(1, round(h * k))), interpolation=cv.INTER_AREA
    )
    rgb = cv.cvtColor(small, cv.COLOR_BGR2RGB)
    return (
        f"P6 {rgb.shape[1]} {rgb.shape[0]} 255 ".encode("ascii")
        + np.ascontiguousarray(rgb).tobytes()
    )
