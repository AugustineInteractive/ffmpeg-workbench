"""What every part of the Timeline Editor uses: helpers, constants and the log
(shared with the Qt window: core/timeline_files.py)."""

from __future__ import annotations

from core.timeline_files import AUTOSAVE_AFTER_MS, SIZES, UNDO_STEPS, autosave_path, clock, remove

PREVIEW = (400, 225)

__all__ = [
    "AUTOSAVE_AFTER_MS",
    "PREVIEW",
    "SIZES",
    "UNDO_STEPS",
    "autosave_path",
    "clock",
    "remove",
]
