"""
core/storage.py - what the app keeps on disk (Settings > Storage): how big
each place is and how to empty the ones that are safe to empty.

* temporary files - each job's scratch folder; ones untouched for an hour
  are left-overs (a job that was killed), newer ones may be in use;
* the cache - previews, encoder tests, the certificate bundle: all made
  again when needed;
* logs - all but today's;
* downloaded models and add-ons - removed one at a time, on request.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from dataclasses import dataclass

from core import paths

STALE_SECONDS = 3600


@dataclass(frozen=True, slots=True)
class Place:
    key: str  # "temp", "cache", "logs", "models", "addons"
    path: str
    can_clear: bool


def temp_root() -> str:
    return os.path.join(tempfile.gettempdir(), paths.APP_SLUG)


def places() -> list[Place]:
    from core import deps

    return [
        Place("temp", temp_root(), True),
        Place("cache", paths.cache_dir(), True),
        Place("logs", paths.log_dir(), True),
        Place("models", paths.models_dir(), False),
        Place("addons", deps.addon_dir(), False),
    ]


def size_of(path: str) -> int:
    """Bytes in *path* (a file, or a folder and everything in it)."""
    if os.path.isfile(path):
        return os.path.getsize(path)
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                continue
    return total


def human(size: int) -> str:
    """1536 -> "1.5 KB"."""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def _remove(path: str) -> int:
    size = size_of(path)
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
    except OSError:
        return 0
    return size


def clear(place: Place, *, now: float | None = None) -> int:
    """Empty *place* as far as is safe; the bytes freed."""
    if not place.can_clear or not os.path.isdir(place.path):
        return 0
    now = time.time() if now is None else now
    freed = 0
    today = time.strftime("%Y-%m-%d", time.localtime(now))
    for entry in os.scandir(place.path):
        try:
            modified = entry.stat(follow_symlinks=False).st_mtime
        except OSError:
            continue
        if place.key == "temp" and now - modified < STALE_SECONDS:
            continue  # a job may be using it
        if place.key == "logs" and time.strftime("%Y-%m-%d", time.localtime(modified)) == today:
            continue  # today's log is being written
        freed += _remove(entry.path)
    return freed


def items(place: Place) -> list[tuple[str, int]]:
    """(name, bytes) of each thing in *place*, biggest first (models, add-ons)."""
    if not os.path.isdir(place.path):
        return []
    found = [(e.name, size_of(e.path)) for e in os.scandir(place.path)]
    return sorted(found, key=lambda x: -x[1])


def remove_item(place: Place, name: str) -> int:
    """Delete one model or add-on (*name* in *place*); the bytes freed."""
    path = os.path.join(place.path, os.path.basename(name))
    return _remove(path) if os.path.exists(path) else 0
