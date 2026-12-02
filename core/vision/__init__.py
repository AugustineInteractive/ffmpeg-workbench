"""
core/vision - what the Vision pack (core/packs.py) makes possible: finding
faces and their features, cutting people or things out of the background,
following an object, hearing what happens in a sound track, and running a
video through Python one frame at a time.

The pack's modules are imported only when one of these is used, so the app
starts as fast as ever and runs fine without the pack.  Modules here import
NumPy at the top: pages import them only after tabs/kit/vision_gate.py has
made sure the pack is ready.
"""

from __future__ import annotations

import importlib
import os
import threading
from typing import Any

from core import packs

_lock = threading.Lock()
_sessions: dict[str, Any] = {}


def _on_path() -> None:
    """An unpacked pack's packages, importable from the start (two quick
    checks; a portable copy's still-packed archive waits for load())."""
    here = packs.folder(packs.VISION)
    if here is not None:
        packs.ensure(packs.VISION)


_on_path()


def load() -> None:
    """Make the pack's packages importable (unpacking a portable copy's
    archive the first time - pass through core.packs.ensure first to show
    progress)."""
    packs.ensure(packs.VISION)


def cv2() -> Any:
    """OpenCV (typed loosely: its stubs are incomplete)."""
    load()
    return importlib.import_module("cv2")


def session(model_file: str) -> Any:
    """An ONNX Runtime session for one of the pack's models (shared, made once)."""
    with _lock:
        found = _sessions.get(model_file)
        if found is None:
            load()
            ort = importlib.import_module("onnxruntime")
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = max(1, min(8, (os.cpu_count() or 2) - 1))
            opts.log_severity_level = 3
            found = ort.InferenceSession(
                packs.model(model_file), sess_options=opts, providers=["CPUExecutionProvider"]
            )
            _sessions[model_file] = found
        return found
