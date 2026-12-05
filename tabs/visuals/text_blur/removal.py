"""Text Blurrer: removing text - the letters found in each chosen box (in the
background, once), as masks for the quick fill and patches for the best quality."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from typing import Any

from core import ffmpeg as ff
from core import tasks
from core.i18n import t
from core.ops import text_remove as trm
from core.ops.region_blur import Region
from core.paths import cache_dir
from tabs.base_tab import CLR
from tabs.visuals.text_blur.items import Hide, Key


class Letters:
    """The letters to remove from *source()* (whose facts are *info()*): *kind()*
    the way chosen, *regions()* the boxes chosen, *duration()* the video's
    length; *status* says what's happening, *found_status()* puts back what
    was found."""

    def __init__(
        self,
        *,
        source: Callable[[], str],
        info: Callable[[], ff.MediaInfo | None],
        kind: Callable[[], Hide],
        regions: Callable[[], list[Region]],
        duration: Callable[[], float],
        status: tk.Label,
        found_status: Callable[[], object],
    ) -> None:
        self._source = source
        self._info = info
        self._kind = kind
        self._regions = regions
        self._duration = duration
        self._status = status
        self._found_status = found_status
        #: the letters found so far (w x h bytes, 255 = fill in)
        self.letters: dict[Key, bytes] = {}
        self._fills: dict[tuple[Key, tuple[int, int]], str] = {}  # quick fill: mask images
        self._masking = False  # letters are being found
        self._after_masks: list[Callable[[], object]] = []  # what waits for them
        self.patches: list[Any] = []  # textfill.Patch: what the preview removes now

    def clear(self) -> None:
        """Another video: nothing found yet."""
        self.letters.clear()
        self._fills.clear()
        self.patches = []

    def removing(self) -> bool:
        return self._kind() in (Hide.FILL, Hide.REMOVE)

    def frame(self) -> tuple[int, int]:
        """The picture the letters are found in: as FFmpeg decodes it (the quick
        fill's mask must be exactly this size), or as the best-quality removal
        reads it (core/vision/frames.open_clip: even sizes)."""
        info = self._info()
        if not (info and info.has_video):
            return (1920, 1080)
        if self._kind() == Hide.REMOVE:
            v = info.require_video()
            return v.width - v.width % 2, v.height - v.height % 2
        return info.require_video().display_size

    def key(self, r: Region) -> Key:
        fw, fh = size = self.frame()
        box = (round(r.x * fw), round(r.y * fh), round(r.w * fw), round(r.h * fh))
        end = r.end if r.end is not None else self._duration()
        return trm.clamp_box(box, size), r.start, end

    def fill_mask(self, r: Region) -> str:
        """The quick fill's mask image for *r* ("" until its letters are found)."""
        key = self.key(r)
        letters = self.letters.get(key)
        if letters is None:
            return ""
        frame = self.frame()
        path = self._fills.get((key, frame))
        if path is None:
            folder = os.path.join(cache_dir(), "text_masks")
            path = self._fills[key, frame] = trm.write_mask(letters, key[0], frame, folder)
        return path

    def missing(self) -> list[Key]:
        if not self.removing():
            return []
        return [k for k in (self.key(r) for r in self._regions()) if k not in self.letters]

    def find(self, then: Callable[[], object]) -> None:
        """Find the letters the removal still needs (in the background), then *then()*."""
        src, todo = self._source(), self.missing()
        if not todo or not src:
            then()
            return
        self._after_masks.append(then)
        if self._masking:
            return
        self._masking = True
        self._status.config(text=t("text_blur.preparing_removal"), fg=CLR["fgdim"])
        height = self.frame()[1]

        def work() -> dict[Key, bytes]:
            return {k: trm.letter_mask(src, k[0], k[1], k[2], height) for k in todo}

        def done(made: dict[Key, bytes]) -> None:
            self._masking = False
            if src != self._source():  # another video since
                self._after_masks = []
                return
            self.letters.update(made)
            self._found_status()
            waiting, self._after_masks = self._after_masks, []
            for fn in dict.fromkeys(waiting):  # each once (they check again themselves)
                fn()

        def failed(exc: BaseException) -> None:
            self._masking = False
            self._after_masks = []
            self._status.config(text=t("text_blur.find_failed", error=str(exc)), fg=CLR["red"])

        tasks.submit(work, on_done=done, on_error=failed, name="TextLetters")

    def make_patches(self, regions: list[Region]) -> list[Any]:
        """The best-quality removal's patches, for the letters found so far."""
        from core.vision.textfill import Patch

        out: list[Any] = []
        for r in regions:
            key = self.key(r)
            letters = self.letters.get(key)
            if letters is not None:
                out.append(Patch(*key[0], mask=letters, start=r.start, end=r.end))
        return out

    def removed_frame(self, path: str, at: float, pw: int, ph: int) -> bytes | None:
        """A preview frame with the best-quality removal (the preview's own thread)."""
        from core.vision import cv2, frames, textfill

        clip = frames.open_clip(path, start=at, length=0.2)
        image = next(frames.frames(clip), None)
        if image is None:
            return None
        done = textfill.fill(image, self.patches, at)
        h, w = done.shape[:2]
        scale = min(pw / w, ph / h)
        cv = cv2()
        small = cv.resize(done, (max(2, round(w * scale)), max(2, round(h * scale))))
        ok, png = cv.imencode(".png", small)
        return bytes(png) if ok else None
