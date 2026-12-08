"""
core/webcam/studio.py - Webcam Studio running: the layers' sources open, the
picture composed again and again in a background loop, the newest one kept
for the page to show (as PPM bytes, ready for Tk), and recordings fed.

The page hands over a new :class:`~core.webcam.compose.Scene` whenever a
setting changes.  A source follows its layer: when the layers change order
(or one is hidden and shown again) a source whose settings are the same keeps
running, wherever it now is; only what is new is started and only what is no
longer used is stopped - so a camera is never opened twice at once.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable, Sequence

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
        self._sources: list[sources.Source | None] = []  # one per scene layer (None: nothing)
        self._stopped: list[sources.Source] = []  # stopped, perhaps still winding down
        self._comp = compose.Compositor(live=True)
        self._lock = threading.Lock()
        self._running = threading.Event()
        self._generation = 0  # which start() the loop running belongs to
        self._loop_thread: tasks.Service | None = None
        self._boxes: dict[int, compose.Box] = {}
        self._last: Image | None = None
        self._ppm: bytes = b""
        self._count = 0
        self.fps_seen = 0.0
        self.instant: record.InstantRecorder | None = None
        self.on_video_end: Callable[[], object] | None = None  # a video layer stopped (no loop)
        self.error = ""

    # ── settings ─────────────────────────────────────────────────────────────

    def set_scene(self, scene: compose.Scene) -> None:
        """Use *scene*; start only the sources it newly needs and stop only those
        it no longer uses (and open sources only while the studio is running)."""
        with self._lock:
            self.scene = scene  # with its sources, in one step: never one without the other
            stopped = self._sync() if self._running.is_set() else []
        for src in stopped:
            src.stop()

    def _sync(self) -> list[sources.Source]:
        """Match the running sources to the scene's layers (under the lock); the
        ones no longer used, to be stopped."""
        wanted = [
            layer.source if layer.visible and _ready(layer.source) else None
            for layer in self.scene.layers
        ]
        keep, unused = match_sources([s.spec if s else None for s in self._sources], wanted)
        stopped = [s for j, s in enumerate(self._sources) if j in unused and s is not None]
        self._stopped = [s for s in self._stopped if s.alive] + stopped
        placed: list[sources.Source | None] = []
        for spec, j in zip(wanted, keep, strict=True):
            if spec is None:
                placed.append(None)
            elif j is not None:
                placed.append(self._sources[j])
            else:  # a camera waits for the one it replaces to let go of the device
                placed.append(sources.Source(spec).start(after=self._stopped))
        self._sources = placed
        return stopped

    def source(self, i: int) -> sources.Source | None:
        with self._lock:
            return self._sources[i] if i < len(self._sources) else None

    def source_of(self, key: int) -> sources.Source | None:
        """The source of the layer whose key is *key* (wherever it now is)."""
        with self._lock:
            for layer, src in zip(self.scene.layers, self._sources, strict=False):
                if layer.key == key:
                    return src
            return None

    def boxes(self) -> dict[int, compose.Box]:
        """Where each layer was last drawn, by its key: (left, top, right,
        bottom) as shares of the picture.  Hidden layers, and layers with no
        picture yet, have none."""
        with self._lock:
            return dict(self._boxes)

    def errors(self) -> list[str]:
        with self._lock:
            return [s.error for s in self._sources if s is not None and s.error]

    # ── running ──────────────────────────────────────────────────────────────

    def start(self) -> None:
        if not self._running.is_set():
            with self._lock:
                self._running.set()
                self._generation += 1
                generation = self._generation
                stopped = self._sync()
            for src in stopped:
                src.stop()
            self._loop_thread = tasks.start_service(
                lambda: self._loop(generation), name="WebcamStudio"
            )

    def stop(self, wait: float = 3.0) -> None:
        """Stop the loop and every source; return once their programs have
        ended (or after *wait* seconds)."""
        self._running.clear()
        with self._lock:
            ending = [s for s in self._sources if s is not None] + self._stopped
            self._sources = [None] * len(self._sources)
            self._stopped = []
            self._boxes = {}
        for src in ending:
            src.stop()
        deadline = time.monotonic() + wait
        for src in ending:
            src.wait(max(0.0, deadline - time.monotonic()))
        loop, self._loop_thread = self._loop_thread, None
        if loop is not None and loop is not threading.current_thread():
            loop.join(max(0.0, deadline - time.monotonic()))

    @property
    def running(self) -> bool:
        return self._running.is_set()

    def _current(self, generation: int) -> bool:
        return self._running.is_set() and self._generation == generation

    def _loop(self, generation: int) -> None:
        start = time.monotonic()
        seen: list[float] = []
        while self._current(generation):
            tick = time.monotonic()
            with self._lock:  # the scene and its sources, as one
                scene = self.scene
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
            self._publish(image, self._comp.placed)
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

    def _publish(self, image: Image, boxes: dict[int, compose.Box]) -> None:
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
            self._boxes = dict(boxes)
            self._count += 1

    def preview(self) -> tuple[bytes, int]:
        """The newest preview (PPM bytes) and its number."""
        with self._lock:
            return self._ppm, self._count

    def photo(self) -> Image | None:
        """A full-size picture of this moment (made now: the preview is smaller)."""
        with self._lock:
            scene = self.scene
            inputs = [s.latest()[0] if s is not None else None for s in self._sources]
        if not any(i is not None for i in inputs):
            return None
        return compose.Compositor(live=False).compose(scene, inputs, 0.0)

    def preview_image(self) -> Image | None:
        """The newest preview picture (as shown)."""
        with self._lock:
            return None if self._last is None else self._last.copy()

    # ── recording ────────────────────────────────────────────────────────────

    def record_take(self, folder: str, mic: str) -> record.TakeRecorder:
        os.makedirs(folder, exist_ok=True)
        with self._lock:
            layers = list(self._sources)
            keys = tuple(layer.key for layer in self.scene.layers)
        take = record.TakeRecorder(folder, layers, mic, keys)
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


def match_sources(
    running: Sequence[sources.Spec | None], wanted: Sequence[sources.Spec | None]
) -> tuple[list[int | None], set[int]]:
    """Which running source each wanted one can be (by equal settings, wherever
    it is; the one at the same place first), and which running ones are left
    over.  *running*/*wanted*: each layer's source settings, None for none."""
    free = {j for j, spec in enumerate(running) if spec is not None}
    keep: list[int | None] = []
    for i, spec in enumerate(wanted):
        found = None
        if spec is not None:
            same_place = i in free and running[i] == spec
            found = i if same_place else next((j for j in sorted(free) if running[j] == spec), None)
        if found is not None:
            free.discard(found)
        keep.append(found)
    return keep, free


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
