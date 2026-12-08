"""gui/kit/drop_route.py - put a dropped file in the file box made for it.

A file dropped on a page (not on one of its boxes) goes where core/drop_route.py
says: a song dropped on the Audio Replacer that already holds a video goes in its
"new audio" box, not over the video.  ``route`` is asked before the page's own
``load_file``."""

from __future__ import annotations

import os
from typing import Any

from core import drop_route, filekinds
from gui.kit.page import FileBox, Page, SaveBox


def _boxes(page: Page) -> list[tuple[str, FileBox]]:
    return [
        (name, box)
        for name, box in vars(page).items()
        if isinstance(box, FileBox) and not isinstance(box, SaveBox)
    ]


def _main_takes(page: Page, path: str) -> bool:
    return any(filekinds.is_kind(path, k) for k in page.accepted_kinds)


def _video_loaded(page: Page) -> bool:
    for var in page.variables().values():
        v: Any = var.get()
        if isinstance(v, str) and os.path.isfile(v) and filekinds.kind_of(v) == "video":
            return True
    return False


def route(page: Page, path: str) -> bool:
    """Put *path* in the box on *page* made for its kind; False when it belongs to
    the page's main file (the caller then uses ``page.load_file``)."""
    boxes = _boxes(page)
    if not boxes:
        return False
    found = drop_route.choose(
        path,
        filekinds.kind_of(path),
        _main_takes(page, path),
        [drop_route.Box(name, box.drop_kind, box.path) for name, box in boxes],
        lambda p, kind: filekinds.is_kind(p, kind),
        video_loaded=_video_loaded(page),
    )
    if found is None:
        return False
    box = dict(boxes)[found]
    box.set(path)
    box.flush()
    return True
