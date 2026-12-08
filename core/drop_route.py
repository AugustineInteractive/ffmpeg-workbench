"""
core/drop_route.py - which file box a dropped (or opened) file belongs in.

A tool page takes a file through its main source (its video, usually).  Many
pages have other file boxes too: subtitles to burn in, a watermark picture, a
LUT, music to put under the video.  A file that the main source doesn't take
- subtitles dropped on the Hard Subber, a PNG on the Image Watermark - goes
to the box made for its kind instead.  Sound dropped on a page whose video is
already loaded goes to the page's own sound box when it has one (the music
for the Music Ducker, the new audio for the Audio Replacer), rather than
replacing the video.

The page side (tabs/kit/drop_route.py) lists the boxes; this decides.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

#: Box kinds that take a tool's main media (never a "second" box to route to).
BROAD_KINDS = frozenset({"media", "video", "media_photos", "any", "subtitle_source"})


@dataclass(frozen=True)
class Box:
    """A file box on a page: its *kind* (tabs/kit/dialogs kinds), what it holds now."""

    key: str
    kind: str
    holds: str = ""


def choose(
    path: str,
    file_kind: str,
    main_takes: bool,
    boxes: Sequence[Box],
    accepts: Callable[[str, str], bool],
    *,
    video_loaded: bool,
) -> str | None:
    """The key of the box *path* (of *file_kind*: "video", "audio", "image",
    "subtitle"...) should go in, or None to hand it to the page's main source.

    *main_takes*: the page's main source accepts this file.  *accepts(path,
    kind)*: a box of *kind* takes this file.  *video_loaded*: the page already
    holds a video."""
    own = [b for b in boxes if b.kind not in BROAD_KINDS and accepts(path, b.kind)]
    if not own:
        return None
    if main_takes:
        # only sound, and only once there is a video to put it with
        if not (file_kind == "audio" and video_loaded):
            return None
    empty = [b for b in own if not b.holds or not os.path.isfile(b.holds)]
    return (empty or own)[0].key


def from_uri(text: str, *, windows: bool = sys.platform == "win32") -> str:
    """A dropped ``file://`` address as a path (percent-escapes undone:
    ``file:///home/me/My%20Clip.mp4`` -> ``/home/me/My Clip.mp4``;
    ``file:///C:/Clips/a.mp4`` -> ``C:/Clips/a.mp4`` on Windows; a network share
    ``file://server/share/a.mp4`` -> ``//server/share/a.mp4``).  Anything else is
    returned as it is."""
    if not text.lower().startswith("file:"):
        return text
    parts = urlsplit(text)
    path = unquote(parts.path)
    host = parts.netloc
    if len(host) == 2 and host[1] == ":" and host[0].isalpha():
        return host + path  # file://C:/Clips/a.mp4 (no third slash): a drive, not a share
    if host and host.lower() != "localhost":
        return f"//{host}{path}"
    if windows and len(path) >= 3 and path[0] == "/" and path[2] == ":":
        return path[1:]  # /C:/Clips -> C:/Clips
    return path
