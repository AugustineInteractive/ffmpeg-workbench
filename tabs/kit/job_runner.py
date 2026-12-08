"""
tabs/kit/job_runner.py - a tool's settings run on files, each its own job in
the Encode Queue: job files (``--job``), the Batch Processor running a tool,
a preset or a custom tab, and Watch Folder.

What to run (:class:`What`) is a tool - or a custom tab - with settings: a job
file's, one of the person's own presets, one of the tool's built-in presets, or
the tool as it opens.  For each file, :class:`JobRunner` does what the
All-in-One Builder does for a step: the tool's page is built in a hidden window
(tabs/builder/step_mode.py), given the file, its settings are put back and its
Render is pressed with the queue switched off - so every check the tool makes
still happens - and what it would have queued becomes a job writing the result
where it belongs (core/job_run.py; names: core/automation.py).

Files are set up one at a time, in order; their jobs run in the queue as usual
(progress, Cancel, errors in the Encode Queue).
"""

from __future__ import annotations

import contextlib
import logging
import os
import shutil
import tkinter as tk
import uuid
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from functools import partial
from typing import Any

from core import automation as auto
from core import custom_tabs, job_run
from core import user_presets as up
from core.i18n import t
from core.paths import temp_dir
from core.queue_manager import Hooks, RenderQueueManager, Work
from tabs.builder import catalog

logger = logging.getLogger("crossfader.job_runner")


# ── what to run ──────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class What:
    """A tool (or custom tab: its id) and the settings to run it with: *settings*
    as presets keep them (None: as the tool opens), and/or *builtin* - one of the
    tool's own presets, chosen in its drop-down first."""

    kind: str
    settings: Mapping[str, Any] | None = None
    builtin: str = ""
    label: str = ""  # how the results' names and the log call it (else the tool's name)

    def name(self) -> str:
        return self.label or catalog.name(self.kind)

    @staticmethod
    def of_job(job: up.Job) -> What:
        settings = auto.job_settings(job.settings, [*job.inputs, job.output])
        return What(job.tool, settings, label=job.name)


def runnable(kind: str) -> bool:
    """True for a tool or custom tab that can run on a file by itself: one file
    in, one file out (the All-in-One Builder's steps)."""
    if custom_tabs.is_custom(kind):
        found = catalog.design(kind)
        return found is not None and found.is_step
    return kind in {tool.value for tool in catalog.STEP_TOOLS}


def why_not(kind: str) -> str:
    """ "" when *kind* can run on files from a job, a folder or a watch; else why not."""
    if runnable(kind):
        return ""
    if custom_tabs.is_custom(kind):
        if catalog.design(kind) is None:
            return t("automation.custom_gone")
        return t("automation.custom_not_step", tab=catalog.name(kind))
    try:
        name = catalog.name(kind)
    except ValueError:
        return t("automation.no_such_tool", tool=kind)
    return t("automation.cant_run", tool=name)


def runnable_kinds() -> list[str]:
    """Every tool and custom tab that can run on files, in the Builder's menu order."""
    return [kind for _section, kinds in catalog.menu() for kind in kinds if runnable(kind)]


# ── a tool's own presets ─────────────────────────────────────────────────────


def builtin_presets(page: tk.Misc) -> list[str]:
    """The presets in *page*'s own preset drop-down (not the person's, marked ★)."""
    from tabs.kit.my_presets import MINE, preset_dropdowns

    for combo in preset_dropdowns(page):
        values = [str(v) for v in combo.cget("values") or ()]
        return [v for v in values if v and not v.startswith(MINE)]
    return []


def choose_builtin(page: tk.Misc, name: str) -> bool:
    """Choose preset *name* in *page*'s own preset drop-down, as a person would."""
    from tabs.kit.my_presets import preset_dropdowns

    for combo in preset_dropdowns(page):
        if name in [str(v) for v in combo.cget("values") or ()]:
            combo.set(name)
            combo.event_generate("<<ComboboxSelected>>")
            return True
    return False


# ── running ──────────────────────────────────────────────────────────────────


class Status(StrEnum):
    QUEUED = "queued"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class Outcome:
    """What happened to one file: queued (*task_id*), then done / failed /
    cancelled; or failed or skipped before it was queued (*message* says why)."""

    target: auto.Target
    status: Status
    output: str = ""
    task_id: str = ""
    message: str = ""


def _queue_enqueue(
    task_name: str,
    output_path: str = "",
    *,
    work: Work,
    hooks: Hooks | None = None,
    inputs: list[str] | None = None,
) -> str:
    return RenderQueueManager.get_instance().enqueue(
        task_name, output_path, work=work, hooks=hooks, inputs=inputs or ()
    )


@dataclass
class _Busy:
    target: auto.Target
    host: Any  # tabs.builder.step_mode.StepHost


@dataclass
class JobRunner:
    """Runs *what* on files (:meth:`add`), one queue job each; *on_event* hears
    every :class:`Outcome` on the UI thread.  *enqueue* is the page's own
    ``enqueue_render`` (so its Cancel reaches the jobs), else the queue's.
    *skip_done*: a file whose result is already there is skipped."""

    owner: tk.Misc
    what: What
    on_event: Callable[[Outcome], object]
    enqueue: Callable[..., str] | None = None
    skip_done: bool = False
    _pending: deque[auto.Target] = field(default_factory=deque[auto.Target])
    _busy: _Busy | None = None
    _running: dict[str, Any] = field(
        default_factory=dict[str, Any]
    )  # task id -> its host (Python jobs) or None
    _taken: set[str] = field(default_factory=set[str])
    _workdir: str = ""
    _closed: bool = False

    def add(self, targets: Iterable[auto.Target]) -> None:
        """Set *targets* up in turn (after any already waiting)."""
        self._pending.extend(targets)
        self._next()

    @property
    def preparing(self) -> bool:
        """Files still being set up (or waiting to be)."""
        return self._busy is not None or bool(self._pending)

    @property
    def running(self) -> int:
        """Jobs queued and not yet finished."""
        return len(self._running)

    def stop(self) -> None:
        """Set no more files up (jobs already queued carry on in the queue)."""
        self._pending.clear()

    def close(self) -> None:
        """Stop, and let go of everything once the queued jobs have finished."""
        self.stop()
        self._closed = True
        self._tidy()

    # ── one file ──────────────────────────────────────────────────────
    def _next(self) -> None:
        if self._busy is not None or not self._pending or self._closed:
            self._tidy()
            return
        target = self._pending.popleft()
        if not os.path.isfile(target.src):
            self._say(Outcome(target, Status.FAILED, message=t("automation.gone")))
            self._later(self._next)
            return
        from tabs.builder.step_mode import StepHost

        if not self._workdir:
            self._workdir = temp_dir("jobs_")
        try:
            host = StepHost(self.owner, self.what.kind, self._workdir, uuid.uuid4().hex[:10])
        except Exception:  # the tool's own bug: logged, this file fails, the rest carry on
            logger.exception("job runner: %s could not be built", self.what.kind)
            self._say(Outcome(target, Status.FAILED, message=t("automation.tool_broke")))
            self._later(self._next)
            return
        self._busy = _Busy(target, host)
        host.load(target.src, partial(self._loaded, self._busy))

    def _loaded(self, busy: _Busy) -> None:
        host = busy.host
        if self.what.settings:
            host.restore(dict(self.what.settings))
        if self.what.builtin and not choose_builtin(host.tab, self.what.builtin):
            self._failed(busy, t("automation.no_preset", preset=self.what.builtin))
            return
        host.capture(partial(self._captured, busy), quiet=True)

    def _captured(self, busy: _Busy, found: Any, said: str) -> None:
        if found is None:
            self._failed(busy, said or t("automation.nothing_queued"))
            return
        cap = job_run.Captured.of(busy.host.input, found.output, found.cmds, found.run)
        target, tool = busy.target, self.what.name()
        if self.skip_done and os.path.exists(target.plain_path(cap.ext, tool)):
            self._failed(busy, t("automation.already_done"), Status.SKIPPED)
            return
        out = target.path(cap.ext, tool, taken=self._taken)
        self._taken.add(os.path.normcase(out))
        try:
            job = job_run.work(cap, target.src, out)
        except ValueError as exc:
            self._failed(busy, str(exc))
            return
        os.makedirs(os.path.dirname(out), exist_ok=True)
        hooks = Hooks(on_complete=partial(self._finished, target, out))
        enqueue = self.enqueue or _queue_enqueue
        tid = enqueue(
            f"{self.what.name()}: {os.path.basename(target.src)}",
            out,
            work=job,
            hooks=hooks,
            inputs=[target.src],
        )
        self._running[tid] = busy.host if cap.is_python else None  # a Python job may read its page
        if not cap.is_python:
            busy.host.destroy()
        self._busy = None
        self._say(Outcome(target, Status.QUEUED, out, tid))
        self._later(self._next)

    def _failed(self, busy: _Busy, message: str, status: Status = Status.FAILED) -> None:
        busy.host.destroy()
        self._busy = None
        self._say(Outcome(busy.target, status, message=message))
        self._later(self._next)

    def _finished(self, target: auto.Target, out: str, tid: str, rc: int) -> None:
        host = self._running.pop(tid, None)
        if host is not None:
            host.destroy()
        task = RenderQueueManager.get_instance().get_task(tid)
        error = task.error if task is not None else ""
        if rc == 0:
            self._say(Outcome(target, Status.DONE, out, tid))
        elif rc < 0:
            self._say(Outcome(target, Status.CANCELLED, out, tid, error))
        else:
            self._say(Outcome(target, Status.FAILED, out, tid, error or f"exit code {rc}"))
        self._tidy()

    # ── helpers ───────────────────────────────────────────────────────
    def _say(self, outcome: Outcome) -> None:
        try:
            self.on_event(outcome)
        except Exception:  # the listener's own bug: logged, the run carries on
            logger.exception("job runner: on_event failed")

    def _later(self, fn: Callable[[], object]) -> None:
        with contextlib.suppress(tk.TclError):
            self.owner.after(0, fn)

    def _tidy(self) -> None:
        """Once nothing is set up or running: the working folder goes."""
        if self._busy is None and not self._pending and not self._running and self._workdir:
            shutil.rmtree(self._workdir, ignore_errors=True)
            self._workdir = ""
