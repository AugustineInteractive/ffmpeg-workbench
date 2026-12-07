"""
core/queue_run.py - one run of the render queue, from the first job queued to
the last one finished, and what to do when it ends (core/power.py).

The queue (core/queue_manager.py) records every job that ends; when nothing is
left waiting or running, the run is over: its :class:`RunOutcome` goes to the
listeners (the window, which then quits, sleeps or shuts down if asked to) and
the next job queued starts a new run.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass

from core.power import WhenDone

logger = logging.getLogger("crossfader.queue")

OnDrained = Callable[["RunOutcome"], object]


@dataclass(frozen=True, slots=True)
class RunOutcome:
    """How the jobs of one run ended."""

    done: int
    failed: int
    cancelled: int

    @property
    def clean(self) -> bool:
        """Every job succeeded."""
        return self.failed == 0 and self.cancelled == 0


class QueueRun:
    """The jobs that ended since the queue was last idle, and the choice of
    what to do when it is idle again (``when_done``, set by the Encode Queue)."""

    def __init__(self) -> None:
        self.when_done = WhenDone.NOTHING
        self._lock = threading.Lock()
        self._ended: dict[str, str] = {}  # task id -> its status ("done", "failed"...)
        self._listeners: list[OnDrained] = []

    def record(self, task_id: str, status: str) -> None:
        """A job ended (done, failed or cancelled)."""
        with self._lock:
            self._ended[task_id] = str(status)

    def forget(self, task_id: str) -> None:
        """A failed job is being run again: its failure no longer counts."""
        with self._lock:
            self._ended.pop(task_id, None)

    def take(self) -> RunOutcome | None:
        """The run is over: how it went (None if no job ended), and start afresh."""
        with self._lock:
            ended, self._ended = list(self._ended.values()), {}
        if not ended:
            return None
        return RunOutcome(
            done=ended.count("done"),
            failed=sum(1 for s in ended if s not in ("done", "cancelled")),
            cancelled=ended.count("cancelled"),
        )

    def on_drained(self, cb: OnDrained) -> None:
        """Call *cb* (on the UI thread) with each run's outcome when it ends."""
        self._listeners.append(cb)

    def remove(self, cb: OnDrained) -> None:
        if cb in self._listeners:
            self._listeners.remove(cb)

    def drained(self, outcome: RunOutcome) -> None:
        """Tell the listeners (from any thread)."""
        from core import ui

        logger.info(
            "queue finished: %d done, %d failed, %d cancelled",
            outcome.done,
            outcome.failed,
            outcome.cancelled,
        )
        for cb in list(self._listeners):
            ui.call_soon(_safe_call, cb, outcome)


def _safe_call(cb: OnDrained, outcome: RunOutcome) -> None:
    try:
        cb(outcome)
    except Exception:  # a listener's bug must not stop the queue
        logger.exception("queue-finished listener failed")
