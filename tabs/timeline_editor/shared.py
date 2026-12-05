"""What every part of the Timeline Editor uses: helpers, constants and the log."""

from __future__ import annotations

import contextlib
import os

SIZES = {
    "1920x1080": (1920, 1080),
    "1080x1920": (1080, 1920),
    "1080x1080": (1080, 1080),
    "1280x720": (1280, 720),
    "3840x2160": (3840, 2160),
}
PREVIEW = (400, 225)
UNDO_STEPS = 100
AUTOSAVE_AFTER_MS = 3000  # quiet time after an edit before the project is kept safe


def autosave_path() -> str:
    """Where an unsaved timeline is kept safe between sessions."""
    from core.paths import data_dir

    return os.path.join(data_dir(), "timeline-autosave.ffwtl")


def remove(path: str) -> None:
    with contextlib.suppress(OSError):
        os.remove(path)


def clock(seconds: float) -> str:
    m, s = divmod(max(0.0, seconds), 60)
    return f"{int(m)}:{s:04.1f}"
