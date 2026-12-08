"""core/queue_view.py - a render-queue job in words, as the Encode Queue lists it:
how long it has run, and how far along it is."""

from __future__ import annotations

from core.i18n import t
from core.queue_manager import RenderTask


def elapsed_text(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f}s"
    m, s = divmod(int(seconds), 60)
    return f"{m}m {s:02d}s"


def progress_text(task: RenderTask, *, bars: bool = True) -> str:
    """What the Progress column shows: a bar (in characters, when *bars*) and the
    percentage while it runs (the raw FFmpeg log line it used to show meant nothing
    to most people)."""
    status = task.status
    if status == "pending":
        return "Waiting"
    if status == "done":
        return ("▰" * 10 + "  " if bars else "") + "Finished"
    if status == "cancelled":
        return "Cancelled"
    if status == "failed":
        return "Failed - " + (task.error.splitlines()[0][:60] if task.error else "see the log")
    if status == "skipped":
        return t("encode_queue.skipped_progress", reason=task.error[:80])
    if task.fraction is None:
        return "Working…"
    filled = round(task.fraction * 10)
    text = ("▰" * filled + "▱" * (10 - filled) + "  " if bars else "") + (
        f"{task.fraction * 100:.0f}%"
    )
    if task.eta is not None and task.fraction < 1:
        text += f" · {elapsed_text(task.eta)} left"
    return text
