"""Quick Trimmer: the source's keyframes - where a lossless cut can start - found
off the UI thread once a video loads, for the timeline to show and the start
mark to snap to."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from core import tasks
from core.ops import trim


class Keyframes:
    """*found()* runs (on the UI thread) once the loaded video's keyframes are known."""

    def __init__(self, found: Callable[[], object]) -> None:
        self.times: list[float] = []
        self._path = ""
        self._found = found

    def load(self, path: str) -> None:
        """Start finding *path*'s keyframes (forgetting the last video's)."""
        self._path = path
        self.times = []
        tasks.submit(
            partial(trim.keyframe_times, path),
            on_done=partial(self._done, path),
            name="TrimmerKeyframes",
        )

    def _done(self, path: str, times: list[float]) -> None:
        if path == self._path:  # not a video loaded before this one
            self.times = times
            self._found()

    def nearest(self, at: float) -> float | None:
        """The keyframe closest to *at* (None until they are known)."""
        return trim.nearest_keyframe(self.times, at)
