"""
core/queue_store.py - the render queue on disk: save the list of jobs to a
file and load it back, and keep the unfinished jobs while the app runs so they
can be offered back after it was closed (or crashed) half way through.

* Only jobs made of commands can be saved; a job a tool runs step by step in
  its own code (a worker function) can't be, and is counted as left out.
* A saved job remembers the files it reads.  When one is gone on loading,
  the job is shown as skipped and never run.
* Jobs that were done stay done (shown, not run again); failed and cancelled
  ones keep their state, so Retry can run them; waiting and running ones are
  queued again from the start.
* The program in each command (FFmpeg, from the app's own folder) is looked up
  again on loading: the app may live somewhere else by then.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import sys
import tempfile
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import IO, Any, cast

from core import paths
from core.errors import InputError
from core.queue_manager import RenderQueueManager, RenderTask, TaskStatus

logger = logging.getLogger("crossfader.queue")

KIND = "ffmpeg-workbench-queue"
VERSION = 1
JOURNAL_NAME = "queue-unfinished.json"


class QueueFileError(InputError):
    """The file isn't a saved queue, or it is damaged."""


@dataclass(frozen=True, slots=True)
class SavedJob:
    """One job as kept on disk."""

    name: str
    output: str
    commands: tuple[tuple[str, ...], ...]
    inputs: tuple[str, ...] = ()
    needs: tuple[str, ...] = ()  # every file the commands read
    duration: float | None = None
    atomic: bool = True
    status: TaskStatus = TaskStatus.PENDING
    error: str = ""

    def missing(self) -> list[str]:
        """The files this job reads that are gone now."""
        return [p for p in dict.fromkeys((*self.inputs, *self.needs)) if not os.path.exists(p)]


@dataclass(frozen=True, slots=True)
class Snapshot:
    """The queue as it can be saved, and how many waiting jobs could not be."""

    jobs: list[SavedJob]
    left_out: int = 0


@dataclass(slots=True)
class RestoreReport:
    """What loading a queue did."""

    queued: int = 0
    done: int = 0
    failed: int = 0  # failed or cancelled last time: shown, ready for Retry
    skipped: list[str] = field(default_factory=list[str])  # job names

    @property
    def total(self) -> int:
        return self.queued + self.done + self.failed + len(self.skipped)


# ── From the queue to the file ──────────────────────────────────────────────


def files_read(commands: Sequence[Sequence[str]], outputs: Iterable[str] = ()) -> tuple[str, ...]:
    """The files *commands* read: every ``-i`` input, and any other argument
    that is the full path of a file that exists - minus the programs, what each
    command writes (its last argument) and *outputs*."""
    made = {os.path.normcase(o) for o in outputs if o}
    found: list[str] = []
    for cmd in commands:
        args = list(cmd)
        for i, arg in enumerate(args[1:-1], start=1):
            key = os.path.normcase(arg)
            if not os.path.isabs(arg) or key in made:
                continue
            if args[i - 1] == "-i" or os.path.isfile(arg):
                found.append(arg)
        if args:
            made.add(os.path.normcase(args[-1]))  # a later command may read it
    return tuple(dict.fromkeys(found))


def saved_job(task: RenderTask) -> SavedJob | None:
    """*task* as it is saved (None: a worker function, which can't be)."""
    if task.worker_fn is not None or not task.cmds:
        return None
    status = TaskStatus(task.status)
    if status in (TaskStatus.ACTIVE, TaskStatus.SKIPPED):  # never finished: run it next time
        status = TaskStatus.PENDING
    return SavedJob(
        name=task.name,
        output=task.output_path,
        commands=tuple(tuple(c) for c in task.cmds),
        inputs=tuple(task.inputs),
        needs=files_read(task.cmds, [task.output_path]),
        duration=task.expected_duration,
        atomic=task.atomic_output,
        status=status,
        error=task.error if status.finished else "",
    )


def snapshot(tasks: Iterable[RenderTask], *, unfinished_only: bool = False) -> Snapshot:
    """The jobs that can be saved; *unfinished_only*: just those still to run."""
    jobs: list[SavedJob] = []
    left_out = 0
    for task in tasks:
        if unfinished_only and task.status.finished:
            continue
        job = saved_job(task)
        if job is not None:
            jobs.append(job)
        elif not task.status.finished:
            left_out += 1
    return Snapshot(jobs, left_out)


def to_json(jobs: Iterable[SavedJob]) -> dict[str, Any]:
    return {
        "kind": KIND,
        "version": VERSION,
        "jobs": [
            {
                "name": j.name,
                "output": j.output,
                "commands": [list(c) for c in j.commands],
                "inputs": list(j.inputs),
                "needs": list(j.needs),
                "duration": j.duration,
                "atomic": j.atomic,
                "status": j.status.value,
                "error": j.error,
            }
            for j in jobs
        ],
    }


def save(path: str, jobs: Iterable[SavedJob]) -> None:
    """Write *jobs* to *path* (whole or not at all).  OSError if it can't be."""
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".queue_", suffix=".json", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(to_json(jobs), fh, indent=1, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise


# ── From the file to the queue ──────────────────────────────────────────────


def _texts(value: object, what: str) -> tuple[str, ...]:
    items = cast("list[object]", value) if isinstance(value, list) else None
    if items is None or not all(isinstance(v, str) for v in items):
        raise QueueFileError(f"This saved queue is damaged ({what}).")
    return tuple(str(v) for v in items)


def _job(raw: Mapping[str, object]) -> SavedJob:
    commands = raw.get("commands")
    if not isinstance(commands, list) or not commands:
        raise QueueFileError("This saved queue is damaged (a job has no commands).")
    duration = raw.get("duration")
    try:
        status = TaskStatus(str(raw.get("status", "pending")))
    except ValueError as exc:
        raise QueueFileError("This saved queue is damaged (a job's state).") from exc
    return SavedJob(
        name=str(raw.get("name", "")) or "job",
        output=str(raw.get("output", "")),
        commands=tuple(_texts(c, "a command") for c in cast("list[object]", commands)),
        inputs=_texts(raw.get("inputs", []), "inputs"),
        needs=_texts(raw.get("needs", []), "needs"),
        duration=float(duration) if isinstance(duration, (int, float)) else None,
        atomic=bool(raw.get("atomic", True)),
        status=TaskStatus.PENDING if status in (TaskStatus.ACTIVE, TaskStatus.SKIPPED) else status,
        error=str(raw.get("error", "")),
    )


def from_json(data: object) -> list[SavedJob]:
    """The jobs in a saved queue; :class:`QueueFileError` if it isn't one."""
    doc = cast("dict[str, object]", data) if isinstance(data, dict) else {}
    if doc.get("kind") != KIND:
        raise QueueFileError("This file is not a saved queue.")
    jobs = doc.get("jobs")
    if not isinstance(jobs, list):
        raise QueueFileError("This saved queue is damaged.")
    found: list[SavedJob] = []
    for raw in cast("list[object]", jobs):
        if not isinstance(raw, dict):
            raise QueueFileError("This saved queue is damaged.")
        found.append(_job(cast("dict[str, object]", raw)))
    return found


def load(path: str) -> list[SavedJob]:
    """Read a saved queue.  :class:`QueueFileError` if it can't be read or isn't one."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise QueueFileError(f"Couldn't read {os.path.basename(path)}: {exc}") from exc
    return from_json(data)


def relocate(cmd: Sequence[str]) -> list[str]:
    """*cmd* with its program looked up again (the app may have moved)."""
    from core import ffmpeg as ff
    from core.hardware import find_binary

    argv = list(cmd)
    if not argv:
        return argv
    base = os.path.splitext(os.path.basename(argv[0]))[0].lower()
    if ff.is_ffmpeg(argv[0]):
        argv[0] = ff.ffmpeg_path()
    elif base == "ffprobe":
        argv[0] = ff.ffprobe_path()
    elif os.path.isabs(argv[0]) and not os.path.exists(argv[0]):
        argv[0] = find_binary(base) or argv[0]
    return argv


def _task(job: SavedJob) -> RenderTask:
    task = RenderTask(
        id=uuid.uuid4().hex[:8],
        name=job.name,
        output_path=job.output,
        cmds=[relocate(c) for c in job.commands],
        expected_duration=job.duration,
        inputs=list(job.inputs),
        atomic_output=job.atomic,
    )
    gone = job.missing() if job.status is not TaskStatus.DONE else []
    if gone:
        task.status = TaskStatus.SKIPPED
        task.error = "Missing: " + ", ".join(os.path.basename(p) for p in gone)
    elif job.status.finished:
        task.status, task.error = job.status, job.error
        task.returncode = 0 if job.status is TaskStatus.DONE else -1
        task.fraction = 1.0 if job.status is TaskStatus.DONE else None
    return task


def restore(jobs: Iterable[SavedJob], queue: RenderQueueManager | None = None) -> RestoreReport:
    """Put saved *jobs* in the queue: waiting ones run, finished ones are shown,
    those whose files are gone are shown as skipped."""
    queue = queue or RenderQueueManager.get_instance()
    report = RestoreReport()
    for job in jobs:
        task = _task(job)
        queue.adopt(task)
        if task.status is TaskStatus.SKIPPED:
            report.skipped.append(job.name)
        elif task.status is TaskStatus.DONE:
            report.done += 1
        elif task.status.finished:
            report.failed += 1
        else:
            report.queued += 1
    logger.info(
        "queue loaded: %d to run, %d done, %d failed, %d skipped",
        report.queued,
        report.done,
        report.failed,
        len(report.skipped),
    )
    return report


# ── The unfinished jobs, kept while the app runs ────────────────────────────


def _lock(fh: IO[bytes]) -> bool:
    """Hold *fh* for this process alone (until it closes, or the process ends)."""
    try:
        fh.seek(0)
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


class Journal:
    """The queue's unfinished jobs, written to disk whenever they change, so a
    queue cut short by closing the app (or a crash) can be offered back on the
    next start.  One window at a time keeps it (:meth:`claim`): a second
    window open at the same time must not offer the first one's jobs."""

    def __init__(self, path: str | None = None) -> None:
        self.path = path or os.path.join(paths.config_dir(), JOURNAL_NAME)
        self._last: tuple[tuple[str, str], ...] | None = None
        self._held: IO[bytes] | None = None

    def claim(self) -> bool:
        """Become the window that keeps the journal.  False if another one does."""
        if self._held is not None:
            return True
        try:
            fh = open(self.path + ".lock", "a+b")  # noqa: SIM115 - held open while the app runs
        except OSError:
            logger.warning("can't keep the queue's unfinished jobs", exc_info=True)
            return False
        if not _lock(fh):
            fh.close()
            return False
        self._held = fh
        return True

    def release(self) -> None:
        if self._held is not None:
            self._held.close()
            self._held = None

    def left_over(self) -> list[SavedJob]:
        """The unfinished jobs a previous session left (empty if none, or unreadable)."""
        if not os.path.exists(self.path):
            return []
        try:
            return [j for j in load(self.path) if not j.status.finished]
        except QueueFileError:
            logger.warning("the queue's unfinished jobs couldn't be read", exc_info=True)
            return []

    def update(self, tasks: Sequence[RenderTask]) -> None:
        """Write the unfinished jobs if they changed (none: remove the file)."""
        waiting = [t for t in tasks if not t.status.finished and t.worker_fn is None and t.cmds]
        key = tuple((t.id, str(t.status)) for t in waiting)
        if key == self._last:
            return
        self._last = key
        try:
            if waiting:
                save(self.path, snapshot(waiting).jobs)
            elif os.path.exists(self.path):
                os.remove(self.path)
        except OSError:
            logger.warning("the queue's unfinished jobs couldn't be kept", exc_info=True)

    def discard(self) -> None:
        """Forget what a previous session left."""
        self._last = None
        with contextlib.suppress(OSError):
            os.remove(self.path)
