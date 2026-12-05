"""
core/shred.py - deleting files so they can't simply be read back.

Each file is written over (random bytes, then zeros), flushed to the disk,
cut to nothing, renamed to a meaningless name and only then deleted - what
``shred -u`` does, without needing it.  A folder is done file by file, then
its empty folders removed.

What it can't promise (and the window says so): on SSDs, memory cards and
filesystems that never write in place (btrfs, ZFS, APFS, and copies kept by
backups or snapshots) the old blocks may survive where no program can reach
them.  Full-disk encryption is the only sure answer there.
"""

from __future__ import annotations

import os
import secrets
import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

CHUNK = 1 << 20  # 1 MiB at a time


@dataclass
class Result:
    """What a secure delete did: the files done, their bytes, and what failed (path, why)."""

    files: int = 0
    size: int = 0
    failed: list[tuple[str, str]] = field(default_factory=list[tuple[str, str]])


def files_in(paths: Iterable[str]) -> list[str]:
    """Every file *paths* names: files as they are, folders' files (all levels)."""
    out: list[str] = []
    for p in paths:
        if os.path.isdir(p) and not os.path.islink(p):
            for root, _dirs, names in os.walk(p):
                out += [os.path.join(root, n) for n in sorted(names)]
        elif os.path.lexists(p):
            out.append(p)
    return out


def _overwrite(path: str, size: int, passes: int) -> None:
    with open(path, "r+b", buffering=0) as fh:
        for n in range(passes + 1):
            fh.seek(0)
            left = size
            while left > 0:
                k = min(CHUNK, left)
                fh.write(b"\0" * k if n == passes else secrets.token_bytes(k))  # zeros last
                left -= k
            fh.flush()
            os.fsync(fh.fileno())
        fh.truncate(0)
        os.fsync(fh.fileno())


def _hide_and_remove(path: str) -> None:
    """Rename to a meaningless name (the old name leaves the folder), then delete."""
    folder = os.path.dirname(path) or "."
    hidden = os.path.join(folder, secrets.token_hex(8))
    os.replace(path, hidden)
    os.remove(hidden)


def shred_file(path: str, passes: int = 1) -> int:
    """Write over, then delete, one file; its size before (a link is only removed)."""
    if os.path.islink(path) or not os.path.isfile(path):
        os.remove(path)
        return 0
    size = os.path.getsize(path)
    _overwrite(path, size, max(1, passes))
    _hide_and_remove(path)
    return size


def shred(
    paths: Iterable[str],
    *,
    passes: int = 1,
    progress: Callable[[int, int], object] | None = None,
) -> Result:
    """Securely delete *paths* (files and folders); *progress(done, total)* after each file."""
    paths = list(paths)
    todo = files_in(paths)
    result = Result()
    for i, path in enumerate(todo):
        try:
            result.size += shred_file(path, passes)
            result.files += 1
        except OSError as exc:
            result.failed.append((path, exc.strerror or str(exc)))
        if progress is not None:
            progress(i + 1, len(todo))
    for p in paths:  # the folders, now empty, deepest first
        if os.path.isdir(p) and not os.path.islink(p):
            for root, _dirs, _names in sorted(os.walk(p), key=lambda w: -len(w[0])):
                if not os.listdir(root):
                    try:
                        os.rmdir(root)
                    except OSError as exc:
                        result.failed.append((root, exc.strerror or str(exc)))
            if os.path.isdir(p) and not os.listdir(p):
                shutil.rmtree(p, ignore_errors=True)
    return result
