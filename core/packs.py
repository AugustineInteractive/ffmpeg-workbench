"""
core/packs.py - the big optional parts that come with the app: the Vision
pack (OpenCV, NumPy, ONNX Runtime and the AI models behind background
removal, motion tracking, face effects, beauty and auto highlights).

Where a pack is found, first match wins:

1. ``packs/<name>/`` beside the app - installed versions ship it ready;
2. ``<data dir>/packs/<name>/`` - where a portable copy unpacked it before
   (the portable ``userdata`` folder);
3. ``packs/<name>.tar.xz`` beside the app - a portable copy's first use: it
   is checked against ``<name>.tar.xz.sha256``, unpacked into 2., and then
   deleted, so the space is only used once.

A finished pack holds ``site/`` (Python packages), ``models/`` and
``VERSION``; it only counts when VERSION matches, so a half-unpacked or old
one is never used.  Running from source, the packages may simply be
installed and the models downloaded to build/vision-cache
(packaging/vision.py), and that is used instead.
"""

from __future__ import annotations

import hashlib
import importlib.util
import logging
import os
import shutil
import sys
import tarfile
from collections.abc import Callable
from typing import Final

from core import paths

logger = logging.getLogger("crossfader.packs")

VISION: Final = "vision"
VERSIONS: Final = {VISION: "1.4.0-1"}
#: the Python packages each pack provides (import names)
MODULES: Final = {VISION: ("numpy", "cv2", "onnxruntime")}

Progress = Callable[[float], object]


class PackError(Exception):
    """The pack is missing or its archive is damaged."""


def _app_packs() -> str:
    return paths.resource_path("packs")


def _user_packs() -> str:
    # the path only: looking for a pack must never create the data folder
    # (unpack() makes it when there is something to put there)
    return os.path.join(paths.base_dir("data"), "packs")


def _complete(folder: str, name: str) -> bool:
    try:
        with open(os.path.join(folder, "VERSION"), encoding="utf-8") as f:
            return f.read().strip() == VERSIONS[name]
    except OSError:
        return False


def folder(name: str) -> str | None:
    """The unpacked pack, if there is one."""
    for base in (_app_packs(), _user_packs()):
        here = os.path.join(base, name)
        if _complete(here, name):
            return here
    return None


def archive(name: str) -> str | None:
    """The portable copy's packed pack, if it is still waiting to be unpacked."""
    path = os.path.join(_app_packs(), f"{name}.tar.xz")
    return path if os.path.isfile(path) else None


def _dev_models() -> str:
    return os.path.join(paths.resource_path("build"), "vision-cache")


def _importable(name: str) -> bool:
    return all(importlib.util.find_spec(m) is not None for m in MODULES[name])


def state(name: str = VISION) -> str:
    """ "ready" (unpacked or installed), "packed" (unpacks on first use) or "missing"."""
    if folder(name) is not None:
        return "ready"
    if archive(name) is not None:
        return "packed"
    if _importable(name) and os.path.isdir(_dev_models()):
        return "ready"
    return "missing"


def available(name: str = VISION) -> bool:
    return state(name) != "missing"


# ── unpacking ─────────────────────────────────────────────────────────────────


def _sha256(path: str, progress: Progress | None, share: float) -> str:
    h = hashlib.sha256()
    size = max(1, os.path.getsize(path))
    done = 0
    with open(path, "rb") as f:
        while chunk := f.read(1 << 22):
            h.update(chunk)
            done += len(chunk)
            if progress is not None:
                progress(share * done / size)
    return h.hexdigest()


def _expected_sha(path: str) -> str:
    try:
        with open(path + ".sha256", encoding="utf-8") as f:
            return f.read().split()[0].strip().lower()
    except (OSError, IndexError):
        return ""


def unpack(name: str, progress: Progress | None = None) -> str:
    """Check and unpack the portable copy's archive into the data folder,
    then delete the archive; the unpacked folder."""
    packed = archive(name)
    if packed is None:
        raise PackError(f"the {name} pack is not here")
    expected = _expected_sha(packed)
    if not expected or _sha256(packed, progress, 0.25) != expected:
        raise PackError(f"{os.path.basename(packed)} is damaged - download the app again")
    target = os.path.join(_user_packs(), name)
    work = target + ".part"
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work, exist_ok=True)
    with tarfile.open(packed, "r:xz") as tf:
        members = tf.getmembers()
        total = max(1, sum(m.size for m in members))
        done = 0
        for m in members:
            tf.extract(m, work, filter="data")  # refuses absolute paths and ../
            done += m.size
            if progress is not None:
                progress(0.25 + 0.75 * done / total)
    if not _complete(work, name):
        shutil.rmtree(work, ignore_errors=True)
        raise PackError(f"{os.path.basename(packed)} does not hold the {name} pack")
    shutil.rmtree(target, ignore_errors=True)
    os.replace(work, target)
    for leftover in (packed, packed + ".sha256"):
        try:
            os.remove(leftover)
        except OSError:  # a read-only copy: it stays, the unpacked one is used
            logger.info("could not delete %s", leftover)
    return target


def ensure(name: str = VISION, progress: Progress | None = None) -> str | None:
    """Make the pack usable: unpack it if need be, put its packages on the
    import path; its folder (None when running from source without one)."""
    here = folder(name)
    if here is None and archive(name) is not None:
        here = unpack(name, progress)
    if here is not None:
        site = os.path.join(here, "site")
        if site not in sys.path:
            sys.path.insert(0, site)
            importlib.invalidate_caches()
        return here
    if state(name) == "missing":
        raise PackError(f"the {name} pack is not installed")
    return None


def model(file: str, name: str = VISION) -> str:
    """The path of one of the pack's models."""
    here = folder(name)
    path = (
        os.path.join(here, "models", file)
        if here is not None
        else os.path.join(_dev_models(), file)
    )
    if not os.path.isfile(path):
        raise PackError(f"{file} is missing from the {name} pack")
    return path
