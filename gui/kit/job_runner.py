"""gui/kit/job_runner.py - a tool's settings run on files, each its own job in the
render queue: the Batch Processor running a tool or a preset, Watch Folder, job
files.  (Tk's tabs/kit/job_runner.py, for the Qt window.)

What to run (:class:`What`) is a tool with settings: a job file's, one of the
person's own presets, one of the tool's built-in presets, or the tool as it
opens.  For each file, :class:`JobRunner` does what the All-in-One Builder does
for a step: the tool's page is made out of sight (:class:`PageHost` - no window,
no QML), given the file, its settings are put back and its main action is
pressed with the queue switched off - so every check the tool makes still
happens - and what it would have queued becomes a job writing the result where
it belongs (core/job_run.py; names: core/automation.py).

Files are set up one at a time, in order; their jobs run in the queue as usual
(progress, Cancel, errors in the Encode Queue).  Which tools can run this way is
core/step_catalog.py; a tool whose Qt page isn't made yet says so.
"""

from __future__ import annotations

import contextlib
import logging
import os
import shutil
import time
import uuid
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from functools import partial
from typing import Any

from core import automation as auto
from core import custom_tabs, job_run, step_catalog, tasks, ui
from core import user_presets as up
from core.i18n import t
from core.paths import temp_dir
from core.queue_manager import Hooks, RenderQueueManager, Work
from core.tools import ToolId, spec
from gui.kit import capture, dialogs
from gui.kit.page import FileBox, Page, SaveBox

logger = logging.getLogger("crossfader.job_runner")

#: what marks the person's own presets in a list of presets
MINE = "★ "


# ── what can run ─────────────────────────────────────────────────────────────


def name(kind: str) -> str:
    """A tool's (or custom tab's) name as the person reads it."""
    from gui.tools import key_of, tool_name

    return tool_name(key_of(kind))


def label(kind: str) -> str:
    """ "✂  Quick Trimmer": how the tool list shows a kind (the text 1.4 saved)."""
    tool = step_catalog.kind_of(kind)
    icon = spec(tool).icon if tool is not None else custom_tabs.DEFAULT_ICON
    return f"{icon}  {name(kind)}"


def _page_spec(kind: str) -> Any:
    from gui import registry

    tool = step_catalog.kind_of(kind)
    return registry.spec_of(tool) if tool is not None else None


def runnable(kind: str) -> bool:
    """A tool that takes one file and makes one file (the Builder's steps)."""
    return kind in {tool.value for tool in step_catalog.STEP_TOOLS}


def why_not(kind: str) -> str:
    """ "" when *kind* can run on files here; else why not."""
    if custom_tabs.is_custom(kind):
        if step_catalog.design(kind) is None:
            return t("automation.custom_gone")
        return t("automation.custom_not_here")
    try:
        ToolId(kind)
    except ValueError:
        return t("automation.no_such_tool", tool=kind)
    if not runnable(kind):
        return t("automation.cant_run", tool=name(kind))
    if _page_spec(kind) is None:
        return t("automation.not_here_yet", tool=name(kind))
    return ""


def runnable_kinds() -> list[str]:
    """Every tool that can run on files, in the Builder's menu order."""
    return [
        kind for _section, kinds in step_catalog.menu_kinds() for kind in kinds if runnable(kind)
    ]


@dataclass(frozen=True)
class What:
    """A tool and the settings to run it with: *settings* as presets keep them
    (None: as the tool opens), and/or *builtin* - one of the tool's own presets."""

    kind: str
    settings: Mapping[str, Any] | None = None
    builtin: str = ""
    label: str = ""  # how the results' names and the log call it (else the tool's name)

    def name(self) -> str:
        return self.label or name(self.kind)

    @staticmethod
    def of_job(job: up.Job) -> What:
        settings = auto.job_settings(job.settings, [*job.inputs, job.output])
        return What(job.tool, settings, label=job.name)


# ── a tool's own presets ─────────────────────────────────────────────────────


def builtin_presets(page: Page) -> list[str]:
    """The presets a page offers of its own (``builtin_presets()``, when it has some)."""
    found: Callable[[], Iterable[object]] | None = getattr(page, "builtin_presets", None)
    return [str(n) for n in found()] if callable(found) else []


def choose_builtin(page: Page, preset: str) -> bool:
    """Choose *page*'s own preset *preset*, as a person would."""
    chooser = getattr(page, "choose_builtin", None)
    return bool(chooser(preset)) if callable(chooser) else False


_BUILTINS: dict[str, list[str]] = {}


def read_builtins(kind: str) -> list[str]:
    """*kind*'s own presets, from its page made out of sight (kept for next time)."""
    if kind not in _BUILTINS:
        found: list[str] = []
        page_spec = _page_spec(kind)
        if page_spec is not None:
            try:
                page = page_spec.load()(None)
                found = builtin_presets(page)
                page.deleteLater()
            except Exception:  # the tool's own bug: logged, and it simply offers no presets
                logger.exception("job runner: %s could not be made", kind)
        _BUILTINS[kind] = found
    return _BUILTINS[kind]


# ── one tool, out of sight ───────────────────────────────────────────────────


@dataclass
class Captured:
    """What a tool would have queued: *cmds* (FFmpeg commands) or *run* (its
    Python job), writing *output*."""

    cmds: list[list[str]] | None
    run: Any
    output: str
    name: str


class PageHost:
    """One tool's page, made without a window, set up to run on one file: where it
    saves points into *workdir*, and what it queues is kept (:attr:`captured`)."""

    def __init__(self, kind: str, workdir: str, uid: str) -> None:
        page_spec = _page_spec(kind)
        if page_spec is None:
            raise ValueError(why_not(kind))
        self.kind, self.workdir, self.uid = kind, workdir, uid
        self.input = ""
        self.captured: list[Captured] = []
        self._managed: set[str] = set()
        self.page: Page = page_spec.load()(None)
        self._install()

    def _install(self) -> None:
        page, work, uid = self.page, self.workdir, self.uid

        def suggest_output(src: str, suffix: str = "edited", ext: str | None = None) -> str:
            del src
            return os.path.join(work, f"{uid}-{suffix}{ext or '.mp4'}")

        def pick_output(default_name: str = "", kind: str = "video", ext: str = ".mp4", title: str | None = None) -> str:  # fmt: skip
            del default_name, kind, title
            return os.path.join(work, f"{uid}-out{ext}")

        def confirm_output(out: str, inputs: object = (), default_ext: str = ".mp4") -> str:
            del inputs
            return out if os.path.splitext(out)[1] else out + default_ext

        def enqueue_render(task_name: str, output_path: str = "", *, work: Work, **_kw: Any) -> str:
            if callable(work):
                self.captured.append(Captured(None, work, output_path, task_name))
            else:
                cmds = [[str(a) for a in c] for c in work]
                out = output_path or (cmds[-1][-1] if cmds and cmds[-1] else "")
                self.captured.append(Captured(cmds, None, out, task_name))
            return f"step-{uid}"

        for attr, fn in (
            ("suggest_output", suggest_output),
            ("pick_output", pick_output),
            ("confirm_output", confirm_output),
            ("enqueue_render", enqueue_render),
        ):
            setattr(page, attr, fn)  # (object.__setattr__ is refused on Qt objects before 3.14)

    def _boxes(self) -> list[FileBox]:
        return [v for v in vars(self.page).values() if isinstance(v, FileBox)]

    def load(self, path: str, done: Callable[[], object]) -> None:
        """Give the tool *path* as its file, then call *done* once it settles."""
        self.input = path
        try:
            if not self.page.load_file(path):
                logger.info("step %s didn't take the file through load_file", self.kind)
        except Exception:  # the tool's own bug: logged, and the step says it couldn't load
            logger.exception("step %s: load_file failed", self.kind)
        for box in self._boxes():  # a box waits for typing to pause: not now
            if not isinstance(box, SaveBox):
                box.flush()
        self._settle(partial(self._adapted, done), time.monotonic(), 0)

    def _settle(self, then: Callable[[], object], since: float, quiet: int) -> None:
        """Wait until the tool's background work (probing, thumbnails) is done."""
        quiet = 0 if tasks.busy() > 0 else quiet + 1
        if quiet >= 5 or time.monotonic() - since > 8.0:
            then()
            return
        ui.after(120, lambda: self._settle(then, since, quiet))

    def _adapted(self, done: Callable[[], object]) -> None:
        """Where the tool saves goes to the work folder; those settings are the host's."""
        for box in self._boxes():
            if isinstance(box, SaveBox):
                box.set(os.path.join(self.workdir, f"{self.uid}-out{box._ext}"))  # noqa: SLF001
        found = capture.variables(self.page)
        self._managed = {
            k
            for k, v in found.items()
            if str(v.get()) == self.input or str(v.get()).startswith(self.workdir)
        }
        done()

    def restore(self, state: Mapping[str, Any]) -> None:
        """Put the settings *state* (as presets keep them) back."""
        capture.restore(self.page, state, self._managed)

    def capture(self, done: Callable[[Captured | None, str], object]) -> None:
        """Press the tool's main action with the queue switched off; *done(captured,
        message)* gets what it would have queued (or None and what it said)."""
        self.captured.clear()
        said: list[str] = []
        originals = {n: getattr(dialogs, n) for n in ("showwarning", "showerror", "showinfo")}

        def told(title: str = "", message: str = "", **_kw: Any) -> None:
            said.append(str(message or title))

        for n in originals:
            setattr(dialogs, n, told)
        try:
            if self.page.main_action is not None:
                self.page.main_action()
        except Exception as exc:  # the tool's own bug: logged, and shown as the file's message
            logger.exception("step %s: render failed", self.kind)
            said.append(str(exc))
        finally:
            for n, fn in originals.items():
                setattr(dialogs, n, fn)
        self._wait(done, said, time.monotonic())

    def _wait(self, done: Callable[[Captured | None, str], object], said: list[str], since: float) -> None:  # fmt: skip
        """Some tools check things in the background before queueing: wait for them."""
        waited = time.monotonic() - since
        if self.captured:
            done(self.captured[0], "\n".join(said))
        elif said or waited > 30 or (tasks.busy() == 0 and waited > 3):
            done(None, "\n".join(s for s in said if s))
        else:
            ui.after(100, lambda: self._wait(done, said, since))

    def destroy(self) -> None:
        with contextlib.suppress(Exception):
            self.page.stop_preview()
            self.page.on_app_closing()
        with contextlib.suppress(RuntimeError):
            self.page.deleteLater()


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


def _queue_enqueue(task_name: str, output_path: str = "", *, work: Work, hooks: Hooks | None = None, inputs: list[str] | None = None) -> str:  # fmt: skip
    return RenderQueueManager.get_instance().enqueue(
        task_name, output_path, work=work, hooks=hooks, inputs=inputs or ()
    )


@dataclass
class JobRunner:
    """Runs *what* on files (:meth:`add`), one queue job each; *on_event* hears
    every :class:`Outcome` on the UI thread.  *enqueue* is the page's own
    ``enqueue_render`` (so its Cancel reaches the jobs), else the queue's.
    *skip_done*: a file whose result is already there is skipped."""

    what: What
    on_event: Callable[[Outcome], object]
    enqueue: Callable[..., str] | None = None
    skip_done: bool = False
    _pending: deque[auto.Target] = field(default_factory=deque[auto.Target])
    _busy: tuple[auto.Target, PageHost] | None = None
    _running: dict[str, PageHost | None] = field(default_factory=dict[str, "PageHost | None"])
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

    def _next(self) -> None:
        if self._busy is not None or not self._pending or self._closed:
            self._tidy()
            return
        target = self._pending.popleft()
        if not os.path.isfile(target.src):
            self._say(Outcome(target, Status.FAILED, message=t("automation.gone")))
            self._later(self._next)
            return
        if not self._workdir:
            self._workdir = temp_dir("jobs_")
        try:
            host = PageHost(self.what.kind, self._workdir, uuid.uuid4().hex[:10])
        except Exception:  # the tool's own bug: logged, this file fails, the rest carry on
            logger.exception("job runner: %s could not be made", self.what.kind)
            self._say(Outcome(target, Status.FAILED, message=t("automation.tool_broke")))
            self._later(self._next)
            return
        self._busy = (target, host)
        host.load(target.src, partial(self._loaded, target, host))

    def _loaded(self, target: auto.Target, host: PageHost) -> None:
        if self.what.settings:
            host.restore(dict(self.what.settings))
        if self.what.builtin and not choose_builtin(host.page, self.what.builtin):
            self._failed(target, host, t("automation.no_preset", preset=self.what.builtin))
            return
        host.capture(partial(self._captured, target, host))

    def _captured(self, target: auto.Target, host: PageHost, found: Captured | None, said: str) -> None:  # fmt: skip
        if found is None:
            self._failed(target, host, said or t("automation.nothing_queued"))
            return
        cap = job_run.Captured.of(host.input, found.output, found.cmds, found.run)
        tool = self.what.name()
        if self.skip_done and os.path.exists(target.plain_path(cap.ext, tool)):
            self._failed(target, host, t("automation.already_done"), Status.SKIPPED)
            return
        out = target.path(cap.ext, tool, taken=self._taken)
        self._taken.add(os.path.normcase(out))
        try:
            job = job_run.work(cap, target.src, out)
        except ValueError as exc:
            self._failed(target, host, str(exc))
            return
        os.makedirs(os.path.dirname(out), exist_ok=True)
        enqueue = self.enqueue or _queue_enqueue
        tid = enqueue(
            f"{tool}: {os.path.basename(target.src)}",
            out,
            work=job,
            hooks=Hooks(on_complete=partial(self._finished, target, out)),
            inputs=[target.src],
        )
        self._running[tid] = host if cap.is_python else None  # a Python job may read its page
        if not cap.is_python:
            host.destroy()
        self._busy = None
        self._say(Outcome(target, Status.QUEUED, out, tid))
        self._later(self._next)

    def _failed(self, target: auto.Target, host: PageHost, message: str, status: Status = Status.FAILED) -> None:  # fmt: skip
        host.destroy()
        self._busy = None
        self._say(Outcome(target, status, message=message))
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

    def _say(self, outcome: Outcome) -> None:
        try:
            self.on_event(outcome)
        except Exception:  # the listener's own bug: logged, the run carries on
            logger.exception("job runner: on_event failed")

    @staticmethod
    def _later(fn: Callable[[], object]) -> None:
        ui.after(0, fn)

    def _tidy(self) -> None:
        """Once nothing is set up or running: the working folder goes."""
        if self._busy is None and not self._pending and not self._running and self._workdir:
            shutil.rmtree(self._workdir, ignore_errors=True)
            self._workdir = ""
