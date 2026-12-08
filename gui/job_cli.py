"""gui/job_cli.py - ``--job FILE``: a job file run from a terminal.

The job's tool is set up on each file out of sight and its work goes through the
render queue, exactly as in the app (gui/kit/job_runner.py), with no window shown.
Progress goes to stderr as ``progress 45%`` lines, each result's path to stdout;
the exit code is 0 when every file was made, else 1.  Ctrl+C cancels."""

from __future__ import annotations

import logging
import os
import signal
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from types import FrameType
from typing import TextIO

from PySide6.QtCore import QCoreApplication, QTimer

from core import automation as auto
from core import user_presets as up
from core.i18n import t
from core.queue_manager import RenderQueueManager
from gui.kit.job_runner import JobRunner, Outcome, Status, What, why_not

logger = logging.getLogger("crossfader.gui.job_cli")

#: how often progress is looked at (milliseconds)
TICK_MS = 400


@dataclass
class _Run:
    total: int
    out: TextIO
    err: TextIO
    runner: JobRunner | None = None
    queued: list[str] = field(default_factory=list[str])
    ended: int = 0
    failed: int = 0
    shown: int = -1
    stop_asked: bool = False
    stopping: bool = False

    def event(self, o: Outcome) -> None:
        name = os.path.basename(o.target.src)
        if o.status is Status.QUEUED:
            self.queued.append(o.task_id)
            print(t("automation.cli_queued", file=name, out=o.output), file=self.err, flush=True)
            if self.stopping:
                RenderQueueManager.get_instance().cancel(o.task_id)
            return
        self.ended += 1
        if o.status is Status.DONE:
            print(o.output, file=self.out, flush=True)
        else:
            self.failed += 1
            reason = o.message.strip().splitlines()[-1] if o.message.strip() else o.status.value
            print(t("automation.cli_failed", file=name, why=reason), file=self.err, flush=True)
        if self.ended >= self.total:
            QCoreApplication.quit()

    def tick(self) -> None:
        if self.stop_asked and not self.stopping:
            self.stopping = True
            self.cancel()
        self.progress()
        runner = self.runner
        if self.stopping and runner is not None and not runner.preparing and not runner.running:
            self.failed += 1  # stopped before every file was made
            QCoreApplication.quit()
            return
        QTimer.singleShot(TICK_MS, self.tick)

    def progress(self) -> None:
        q = RenderQueueManager.get_instance()
        done: float = self.ended
        for tid in self.queued:
            task = q.get_task(tid)
            if task is not None and not task.status.finished:
                done += task.fraction or 0.0
        percent = int(100 * done / max(1, self.total))
        if percent != self.shown:
            self.shown = percent
            print(f"progress {percent}%", file=self.err, flush=True)

    def cancel(self) -> None:
        print(t("automation.cli_cancelling"), file=self.err, flush=True)
        if self.runner is not None:
            self.runner.stop()
        q = RenderQueueManager.get_instance()
        for tid in self.queued:
            q.cancel(tid)


def run(
    job: up.Job,
    targets: Sequence[auto.Target],
    *,
    out: TextIO | None = None,
    err: TextIO | None = None,
) -> int:
    """Run *job* on *targets* with the app's queue (the window made but not shown);
    0 when every result was made."""
    from gui import app

    to_out: TextIO = out or sys.stdout
    to_err: TextIO = err or sys.stderr
    problem = why_not(job.tool)
    if problem:
        print(problem, file=to_err)
        return 1
    # nothing is shown, so no display is needed (a server, a script, xvfb not required)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    window = app.build(show=False)
    state = _Run(len(targets), to_out, to_err)
    runner = state.runner = JobRunner(What.of_job(job), on_event=state.event)

    def interrupted(_sig: int, _frame: FrameType | None) -> None:
        state.stop_asked = True  # acted on by the next tick, on the window's thread

    old = signal.signal(signal.SIGINT, interrupted)
    try:
        QTimer.singleShot(0, lambda: runner.add(list(targets)))
        QTimer.singleShot(TICK_MS, state.tick)
        window.app.exec()
    finally:
        signal.signal(signal.SIGINT, old)
        runner.close()
        app.shut(window)
    state.progress()
    return 0 if state.failed == 0 and state.ended >= state.total else 1
