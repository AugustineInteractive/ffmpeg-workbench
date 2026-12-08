"""
core/webcam/sources.py - where a Webcam Studio layer's pictures come from,
live: a camera, a video (or several, one after another, looping) or a
still picture.

Each source reads in its own background loop and keeps only the newest
frame, so a slow effect never makes the camera fall behind; the studio
takes the newest one each tick.  A video plays at its own speed and
remembers what it played when (for putting its sound into a recording).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import numpy.typing as npt

from core import ffmpeg as ff
from core import proc as _proc
from core import tasks
from core.webcam import devices

Image = npt.NDArray[np.uint8]
MAX_SIDE = 1920  # videos and pictures are read no bigger than this


@dataclass(frozen=True)
class Spec:
    """What a layer shows: ``kind`` "camera" (``camera`` + size + fps),
    "video" (``paths``, ``loop``) or "picture" (``paths[0]``)."""

    kind: str = "camera"
    camera: devices.Camera | None = None
    width: int = 1280
    height: int = 720
    fps: int = 30
    paths: tuple[str, ...] = ()
    loop: bool = True
    start: float = 0.0  # where the first video starts (seconds)
    restart: int = 0  # a new number makes an otherwise equal source start again


@dataclass(frozen=True)
class Played:
    """A stretch of a video that played: *path* from *at* seconds, starting
    *wall* (time.monotonic) - so its sound can be put back in sync."""

    path: str
    at: float
    wall: float


@dataclass
class Source:
    spec: Spec
    _frame: Image | None = field(default=None, init=False)
    _seq: int = field(default=0, init=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False)
    _stop: threading.Event = field(default_factory=threading.Event, init=False)
    _proc: Any = field(default=None, init=False)
    _thread: threading.Thread | None = field(default=None, init=False)
    _after: tuple[Source, ...] = field(default=(), init=False)
    played: list[Played] = field(default_factory=list[Played], init=False)
    error: str = field(default="", init=False)
    ended: bool = field(default=False, init=False)

    def start(self, after: Sequence[Source] = ()) -> Source:
        """Start reading; first wait for the sources *after* (just stopped) to
        let go of their device - a camera can be open in one place only."""
        if self.spec.kind == "picture":
            self._picture()
        else:
            self._after = tuple(after)
            self._thread = tasks.start_service(self._run, name=f"Webcam-{self.spec.kind}")
        return self

    def latest(self) -> tuple[Image | None, int]:
        """The newest frame and its number (it changes when a new one arrives)."""
        with self._lock:
            return self._frame, self._seq

    def stop(self) -> None:
        """Ask it to stop (its program is ended now; its reader soon after)."""
        self._stop.set()
        proc, self._proc = self._proc, None
        if proc is not None:
            _proc.kill_tree(proc, grace=0.5)

    def wait(self, timeout: float = 3.0) -> bool:
        """Wait until the reader has ended (its program with it); False when it
        is still going after *timeout* seconds."""
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)
        return not self.alive

    @property
    def alive(self) -> bool:
        """Still reading, or still holding its program."""
        thread = self._thread
        return (thread is not None and thread.is_alive()) or self._proc is not None

    # ── reading ──────────────────────────────────────────────────────────────

    def _put(self, image: Image) -> None:
        with self._lock:
            self._frame = image
            self._seq += 1

    def _picture(self) -> None:
        from core.vision import cv2

        cv = cv2()
        path = self.spec.paths[0] if self.spec.paths else ""
        image = cv.imread(path, cv.IMREAD_COLOR)
        if image is None:
            self.error = f"Could not open {path}"
            return
        h, w = image.shape[:2]
        if max(w, h) > MAX_SIDE:
            k = MAX_SIDE / max(w, h)
            image = cv.resize(image, (round(w * k), round(h * k)), interpolation=cv.INTER_AREA)
        self._put(image)

    def _run(self) -> None:
        for before in self._after:
            before.wait()
        self._after = ()
        if self._stop.is_set():
            return
        if self.spec.kind == "camera":
            self._camera()
            return
        first = True
        while not self._stop.is_set():
            for path in self.spec.paths:
                if self._stop.is_set():
                    return
                self._play(path, self.spec.start if first else 0.0)
                first = False
            if not self.spec.loop:
                self.ended = True
                return

    def _camera(self) -> None:
        s = self.spec
        if s.camera is None:
            self.error = "No camera chosen"
            return
        w, h = devices.nearest_size(s.camera, s.width, s.height)
        # every frame at full size (a recording keeps them); the studio makes
        # the preview smaller, so 4K costs the preview little
        cmd = [
            ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-v", "error",
            *devices.camera_input(s.camera, w, h, devices.capture_fps(w, h, s.fps)),
            "-vf", f"scale={w}:{h}", "-pix_fmt", "bgr24", "-f", "rawvideo", "-",
        ]  # fmt: skip
        self._read(cmd, w, h)
        if not self._stop.is_set() and not self.error:
            self.error = "The camera stopped sending pictures (is another app using it?)"

    def _play(self, path: str, at: float = 0.0) -> None:
        info = ff.try_probe(path)
        if info is None or not info.has_video:
            self.error = f"Could not play {path}"
            time.sleep(0.5)
            return
        w, h = info.width, info.height
        if max(w, h) > MAX_SIDE:
            k = MAX_SIDE / max(w, h)
            w, h = round(w * k), round(h * k)
        w, h = w - w % 2, h - h % 2
        cmd = [
            ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-v", "error", "-readrate", "1",
            *(["-ss", f"{at:.3f}"] if at > 0 else []), "-i", path, "-map", "0:v:0", "-vf", f"scale={w}:{h}", "-pix_fmt", "bgr24",
            "-f", "rawvideo", "-",
        ]  # fmt: skip
        self.played.append(Played(path, at, time.monotonic()))
        self._read(cmd, w, h)

    def _read(self, cmd: list[str], w: int, h: int) -> None:
        size = w * h * 3
        try:
            proc = _proc.spawn(cmd, stdout=_proc.PIPE, stderr=_proc.PIPE)
        except (OSError, _proc.ProcessError) as exc:
            self.error = str(exc)
            return
        self._proc = proc
        try:
            while not self._stop.is_set() and proc.stdout is not None:
                buf: bytes = proc.stdout.read(size)
                if len(buf) < size:
                    break
                image: Image = np.ndarray((h, w, 3), dtype=np.uint8, buffer=buf)
                self._put(image)
        finally:
            _proc.kill_tree(proc, grace=0.3)
            if self._proc is proc:
                self._proc = None
            err = proc.stderr.read().decode("utf-8", "replace").strip() if proc.stderr else ""
            if err and not self._stop.is_set() and self.spec.kind == "camera":
                self.error = err.splitlines()[-1][:300]
