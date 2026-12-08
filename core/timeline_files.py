"""core/timeline_files.py - what both windows' Timeline Editors share besides the
project itself (core/timeline.py): the picture sizes offered, how many undo
steps are kept, where an unsaved timeline is kept safe between sessions, and
the playhead's clock."""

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
FRAME_RATES = ("24", "25", "30", "50", "60")
UNDO_STEPS = 100
AUTOSAVE_AFTER_MS = 3000  # quiet time after an edit before the project is kept safe
EXTENSION = ".ffwtl"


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
