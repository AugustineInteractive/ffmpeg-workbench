"""gui/kit/page.py - the Python half of every tool page.

A page is a :class:`Page` (its settings, what its buttons do) and a QML file (how
it looks).  The QML gets the page as ``page`` and binds to:

* ``page.vars.<name>``  - every :class:`~gui.kit.var.Var` the page holds (made in
  its ``__init__``), by the attribute name (``self.mode_var`` -> ``page.vars.mode_var``).  Those names are
  also what presets, job files and Builder recipes save, as in 1.4.
* ``page.parts.<name>`` - the page's other parts: file boxes (:class:`FileBox`),
  logs (:class:`Log`), jobs (:class:`Job`).
* ``page.job``, ``page.log`` - the main job's progress and what it printed.
* ``page.render()`` - the page's main action (its big button, Ctrl+S).

The rest is what BaseTab gave the Tk pages, minus the drawing: queueing FFmpeg
(``run_ffmpeg``), the result afterwards (``show_result``), choosing and
checking files (``pick_source``, ``suggest_output``, ``confirm_output``),
``load_file`` for drops and File > Open.  So a page's logic ports nearly as it
was: ``messagebox`` becomes :mod:`gui.kit.dialogs`, ``btn``/``console``
arguments may stay or go (the page's own job and log are used).
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import TYPE_CHECKING, Any, ClassVar

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ffmpeg as ff
from core import filekinds, logs, outputs, proc, settings, tasks, ui
from core.drop_route import from_uri
from core.hardware import open_in_explorer, reveal_file
from core.i18n import t, t_or
from core.queue_manager import Hooks, RenderQueueManager, RenderTask, TaskContext, Work
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.var import StringVar, Var

logger = logging.getLogger("crossfader.gui")


# ── the log under a page ─────────────────────────────────────────────────────


class Log(QObject):
    """What a page's jobs printed (thread-safe to add to); QML shows ``text``."""

    changed = Signal()
    MAX_LINES = 3000

    def __init__(self) -> None:
        super().__init__()
        self._lines: list[str] = []
        self._text = ""

    def _get_text(self) -> str:
        return self._text

    text = Property(str, _get_text, notify=changed)  # type: ignore[assignment]

    def append(self, msg: str, tag: str = "") -> None:
        if not ui.on_main_thread():
            ui.call_soon(self.append, msg, tag)
            return
        self._lines.extend(str(msg).splitlines() or [""])
        del self._lines[: -self.MAX_LINES]
        self._text = "\n".join(self._lines)
        self.changed.emit()

    def __call__(self, target: object, msg: object = None, tag: str = "") -> None:
        """``page.log(msg)``, or as the Tk pages wrote it, ``page.log(console, msg)``."""
        if msg is None:
            self.append(str(target), tag)
        else:
            (target if isinstance(target, Log) else self).append(str(msg), tag)

    @Slot()
    def clear(self) -> None:
        self._lines.clear()
        self._text = ""
        self.changed.emit()

    def lines(self) -> list[str]:
        return list(self._lines)


# ── a job's progress, for the page's big button ──────────────────────────────


class Job(QObject):
    """One job's state as the page's button shows it: idle, queued, running (with a
    fraction done, or -1 when the length isn't known)."""

    changed = Signal()

    def __init__(self, cancel: Callable[[str], object] | None = None) -> None:
        super().__init__()
        self._state = "idle"
        self._fraction = -1.0
        self._task_id = ""
        self._cancel = cancel
        self._started = 0.0

    def _get_state(self) -> str:
        return self._state

    def _get_fraction(self) -> float:
        return self._fraction

    def _get_busy(self) -> bool:
        return self._state != "idle"

    state = Property(str, _get_state, notify=changed)  # type: ignore[assignment]
    fraction = Property(float, _get_fraction, notify=changed)  # type: ignore[assignment]
    busy = Property(bool, _get_busy, notify=changed)  # type: ignore[assignment]

    @property
    def task_id(self) -> str:
        return self._task_id

    def queued(self, task_id: str) -> None:
        self._task_id, self._state, self._fraction = task_id, "queued", -1.0
        self._started = time.monotonic()
        self.changed.emit()

    def running(self, fraction: float | None = None) -> None:
        self._state = "running"
        self._fraction = -1.0 if fraction is None else max(0.0, min(1.0, fraction))
        self.changed.emit()

    def done(self) -> None:
        self._state, self._fraction, self._task_id = "idle", -1.0, ""
        self.changed.emit()

    @Slot()
    def cancel(self) -> None:
        # the second half of a double-click on the button that started it is not a cancel
        if self._task_id and self._cancel is not None and time.monotonic() - self._started > 0.8:
            self._cancel(self._task_id)


# ── file boxes ───────────────────────────────────────────────────────────────


class FileBox(QObject):
    """A box holding one file's path (Tk's FileRow): typed, browsed, or dropped.

    ``path`` reads the box as it is now; *on_change(path)* runs (a moment after
    typing stops) when it holds a file that exists; ``info`` is a short line about
    that file ("1920×1080 · 2:10 · H.264") for the QML to show under it."""

    changed = Signal()
    infoChanged = Signal()

    def __init__(
        self,
        var: StringVar | None = None,
        *,
        kind: str = "video",
        drops: str = "",
        on_change: Callable[[str], object] | None = None,
        describe: bool = True,
    ) -> None:
        super().__init__()
        self.var = var if var is not None else StringVar()
        self._kind = kind
        self._drops = drops
        self._on_change = on_change
        self._describe = describe
        self._info = ""
        self._pending: str | None = None
        self.var.trace_add("write", lambda *_: self._edited())

    # Python side (as FileRow) ────────────────────────────────────────────────
    @property
    def path(self) -> str:
        return str(self.var.get()).strip().strip('"').strip()

    def set(self, path: str) -> None:
        self.var.set(path)

    def flush(self) -> None:
        """Run *on_change* now rather than after the pause (a drop, a test)."""
        self._fire()

    @property
    def kind(self) -> str:
        return self._kind

    @property
    def drop_kind(self) -> str:
        """The kind of file a drop puts here."""
        return self._drops or self._kind

    # QML side ──────────────────────────────────────────────────────────────
    def _get_kind(self) -> str:
        return self._kind

    def _get_info(self) -> str:
        return self._info

    def _get_text(self) -> str:
        return str(self.var.get())

    def _set_text(self, value: str) -> None:
        self.var.set(value)

    qmlKind = Property(str, _get_kind, constant=True)  # type: ignore[assignment]
    info = Property(str, _get_info, notify=infoChanged)  # type: ignore[assignment]
    text = Property(str, _get_text, _set_text, notify=changed)  # type: ignore[assignment]

    @Slot()
    def browse(self) -> None:
        start = self.path if self.path and os.path.exists(os.path.dirname(self.path)) else ""
        path = dialogs.ask_open(self._kind, initial=start)
        if path:
            self.set(path)
            self.flush()

    @Slot("QVariantList", result=bool)
    def drop(self, urls: Sequence[Any]) -> bool:
        """Files dropped on this box: the first one that is a file goes in."""
        for url in urls:
            path = _local_path(url)
            if path and os.path.isfile(path):
                self.set(path)
                self.flush()
                return True
        return False

    @Slot()
    def clear(self) -> None:
        self.set("")

    @Slot()
    def openFolder(self) -> None:
        if self.path:
            reveal_file(self.path) if os.path.exists(self.path) else open_in_explorer(
                os.path.dirname(self.path)
            )

    # what happens on a change ───────────────────────────────────────────────
    def _edited(self) -> None:
        self.changed.emit()
        if self._info:
            self._info = ""
            self.infoChanged.emit()
        if self._pending is not None:
            return
        self._pending = "waiting"
        _loop_after(400, self._waited)

    def _waited(self) -> None:
        if self._pending is not None:  # (not already run by flush())
            self._fire()

    def _fire(self) -> None:
        self._pending = None
        path = self.path
        if not path or not os.path.isfile(path):
            return
        if self._on_change is not None:
            self._on_change(path)
        if self._describe and filekinds.kind_of(path) in ("video", "audio"):
            try:
                tasks.submit(
                    lambda: _describe(path),
                    on_done=lambda text: self._described(path, text),
                    name="describe file",
                )
            except RuntimeError:  # the app is closing: nobody will read it
                logger.debug("describe %s: too late", path)

    def _described(self, path: str, text: str) -> None:
        if path == self.path and text != self._info:
            self._info = text
            self.infoChanged.emit()


class SaveBox(FileBox):
    """Where to save (Tk's SaveRow): Choose… opens a save dialog; a *suggest()*
    name fills the box when it's empty and the person asks for one."""

    def __init__(
        self,
        var: StringVar | None = None,
        *,
        kind: str = "video",
        ext: str = ".mp4",
        suggest: Callable[[], str] | None = None,
    ) -> None:
        super().__init__(var, kind=kind, describe=False)
        self._ext = ext
        self._suggest = suggest

    @Slot()
    def browse(self) -> None:
        current = self.path or (self._suggest() if self._suggest else "")
        path = dialogs.ask_save(current, kind=self._kind, defaultextension=self._ext)
        if path:
            self.set(path)

    def drop(self, urls: Sequence[Any]) -> bool:  # an output box takes no drops
        return False


class FolderBox(FileBox):
    """A folder (Tk's FolderRow)."""

    def __init__(
        self, var: StringVar | None = None, *, on_change: Callable[[str], object] | None = None
    ) -> None:
        super().__init__(var, kind="folder", on_change=on_change, describe=False)

    @Slot()
    def browse(self) -> None:
        path = dialogs.ask_directory(initial=self.path)
        if path:
            self.set(path)

    def _fire(self) -> None:
        self._pending = None
        if self._on_change is not None and os.path.isdir(self.path):
            self._on_change(self.path)

    def drop(self, urls: Sequence[Any]) -> bool:
        for url in urls:
            path = _local_path(url)
            if path and os.path.isdir(path):
                self.set(path)
                return True
        return False


def _local_path(url: Any) -> str:
    text = url.toString() if hasattr(url, "toString") else str(url)
    if hasattr(url, "isLocalFile") and url.isLocalFile():
        return str(url.toLocalFile())
    return from_uri(text)


def _describe(path: str) -> str:
    """ "1920×1080 · 25 fps · 2:10 · H.264 / AAC" - a file at a glance."""
    info = ff.try_probe(path)
    if info is None:
        return t_or("files.unreadable", "Not a file FFmpeg can read")
    bits: list[str] = []
    if info.has_video:
        v = info.require_video()
        w, h = v.display_size
        bits.append(f"{w}×{h}")
        if v.fps:
            bits.append(f"{v.fps:.3g} fps")
    if info.duration:
        bits.append(_clock(info.duration))
    codecs = [s.codec for s in (info.video, info.audio) if s is not None and s.codec]
    if codecs:
        bits.append(" / ".join(c.upper() for c in codecs))
    return " · ".join(bits)


def _clock(seconds: float) -> str:
    s = round(seconds)
    h, rest = divmod(s, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _loop_after(ms: int, fn: Callable[[], object]) -> None:
    ui.after(ms, fn)


# ── the page ─────────────────────────────────────────────────────────────────


class Page(QObject):
    """The Python half of a tool page (see the module's docstring)."""

    #: which tool this page is (set by each page class)
    TOOL: ClassVar[ToolId | None] = None
    #: kinds of file a drop on the page (not on a box) may be (core/filekinds.py)
    accepted_kinds: ClassVar[tuple[str, ...]] = ("media",)
    #: settings a page has renamed: {old attribute path: new} (old recipes still load)
    RECIPE_KEYS: ClassVar[dict[str, str]] = {}

    titleChanged = Signal()

    def __init__(self, shell: Any = None) -> None:
        super().__init__()
        self._shell = shell
        self._vars: dict[str, QObject] = {}
        self._parts: dict[str, QObject] = {}
        self._var_names: dict[str, Var[Any]] = {}
        self._active_tasks: set[str] = set()
        self.last_task: RenderTask | None = None
        self.preview_proc: proc.Popen[bytes] | None = None
        self._page_log = Log()
        self._page_job = Job(self.cancel_render)
        #: the page's main action (its big button, Ctrl+S); set by the page
        self.main_action: Callable[[], object] | None = None

    # every Var and part set on the page is seen by its QML
    def __setattr__(self, name: str, value: Any) -> None:
        super().__setattr__(name, value)
        if name.startswith("__"):
            return
        if isinstance(value, Var):
            self._var_names[name] = value
            self._vars[name] = value
        elif isinstance(value, (FileBox, Log, Job)) or (
            isinstance(value, QObject) and getattr(value, "page_part", False)
        ):
            parts = self.__dict__.get("_parts")
            if parts is not None:
                parts[name] = value

    def _get_vars(self) -> dict[str, QObject]:
        return self._vars

    def _get_parts(self) -> dict[str, QObject]:
        return self._parts

    def _get_log(self) -> Log:
        return self._page_log

    def _get_job(self) -> Job:
        return self._page_job

    def _get_tool(self) -> str:
        return self.TOOL.value if self.TOOL is not None else ""

    # made in __init__, before the QML: a page's Vars and parts are fixed from then on
    vars = Property("QVariantMap", _get_vars, constant=True)  # type: ignore[assignment]
    parts = Property("QVariantMap", _get_parts, constant=True)  # type: ignore[assignment]
    if TYPE_CHECKING:  # what Python code sees; QML sees the Qt properties below
        log: Log
        job: Job
    else:
        log = Property(QObject, _get_log, constant=True)
        job = Property(QObject, _get_job, constant=True)
    tool = Property(str, _get_tool, constant=True)  # type: ignore[assignment]

    def variables(self) -> dict[str, Var[Any]]:
        """Every Var on the page, by attribute name."""
        return dict(self._var_names)

    # ── what the window asks of a page ──────────────────────────────────────
    def shell(self) -> Any:
        return self._shell

    @Slot()
    def render(self) -> None:
        """The main action (the big button, Ctrl+S), unless a job is already running."""
        if self.main_action is not None and not self._page_job.busy:
            self.main_action()

    def transport(self) -> Any:
        return None

    def stop_preview(self) -> None:
        """Stop what this page is playing: a player it started, and its previews."""
        player, self.preview_proc = self.preview_proc, None
        if player is not None:
            proc.kill_tree(player)
        from gui.kit.compare import Compare
        from gui.kit.preview import Preview

        for part in list(vars(self).values()):
            if isinstance(part, (Preview, Compare)) and part.playing:
                part.stop()

    def on_app_closing(self) -> None:
        """Finish anything that must not be cut off when the app quits (override)."""

    def on_show(self) -> None:
        """The page came into view (override)."""

    def on_hide(self) -> None:
        """The page went out of view: stop previews (override for more)."""
        self.stop_preview()

    # ── logging ─────────────────────────────────────────────────────────────
    def log_line(self, msg: str, tag: str = "") -> None:
        self._page_log.append(msg, tag)

    def log_tagged(self, console: Log | None, msg: str, tag: str = "") -> None:
        (console or self._page_log).append(msg, tag)

    def log_debug(self, msg: str) -> None:
        logs.get("tab").debug(msg)

    def call_ui(self, fn: Callable[..., object], *args: object, **kwargs: object) -> None:
        ui.call_soon(fn, *args, **kwargs)

    def after(self, ms: int, fn: Callable[[], object]) -> str:
        return ui.after(ms, fn)

    # ── files ──────────────────────────────────────────────────────────────
    def probe(self, path: str) -> ff.MediaInfo | None:
        return ff.try_probe(path) if path else None

    def pick_source(self, kind: str = "media", title: str | None = None) -> str:
        return dialogs.ask_open(kind, title=title or t("btn.browse"))

    def pick_sources(self, kind: str = "media", title: str | None = None) -> list[str]:
        return dialogs.ask_open_many(kind, title=title or t("btn.browse"))

    def pick_output(
        self,
        default_name: str = "",
        kind: str = "video",
        ext: str = ".mp4",
        title: str | None = None,
    ) -> str:
        return dialogs.ask_save(default_name, kind=kind, defaultextension=ext, title=title or "")

    def suggest_output(self, src: str, suffix: str = "edited", ext: str | None = None) -> str:
        return outputs.suggest_output(src, suffix, ext)

    def confirm_output(
        self, out: str, inputs: Sequence[str] = (), default_ext: str = ".mp4"
    ) -> str | None:
        return dialogs.confirm_output(out, inputs, default_ext)

    def load_file(self, path: str) -> bool:
        """*path* dropped on the page or opened with File > Open: the page's main file.
        Pages override this, or have ``on_source_loaded(path)``; by default the
        usual source box (``src_row``) or Var (``src_var``) takes it."""
        loaded = False
        box = getattr(self, "src_row", None)
        if isinstance(box, FileBox):
            box.set(path)
            box.flush()
            loaded = True
        else:
            for attr in ("_src_var", "src_var", "source_var", "input_var", "_input_var"):
                var = getattr(self, attr, None)
                if isinstance(var, StringVar):
                    var.set(path)
                    loaded = True
                    break
        hook = getattr(self, "on_source_loaded", None)
        if callable(hook):
            hook(path)
            loaded = True
        return loaded

    def goto_tool(self, tool: ToolId | str) -> Any:
        return self._shell.show_page(tool) if self._shell is not None else None

    @Slot(str)
    def openFolder(self, path: str = "") -> None:
        """Show the last file this page made (or *path*) in the file manager."""
        target = path or self.last_output()
        if target and os.path.exists(target):
            reveal_file(target)
        elif target and os.path.isdir(os.path.dirname(target)):
            open_in_explorer(os.path.dirname(target))

    # ── the render queue ────────────────────────────────────────────────────
    def enqueue_render(
        self,
        task_name: str,
        output_path: str = "",
        *,
        work: Work,
        hooks: Hooks | None = None,
        expected_duration: float | None = None,
        inputs: Sequence[str] = (),
        atomic_output: bool = True,
    ) -> str:
        """Queue *work* (commands run in order, or ``fn(progress, cancelled[, ctx])``);
        *hooks* run on the GUI thread, ``on_complete(task_id, rc)`` always."""
        hooks = hooks or Hooks()
        page_done = hooks.on_complete

        def _done(task_id: str, rc: int) -> None:
            self._active_tasks.discard(task_id)
            if page_done:
                page_done(task_id, rc)

        task_id = RenderQueueManager.get_instance().enqueue(
            task_name,
            output_path,
            work=work,
            hooks=replace(hooks, on_complete=_done),
            expected_duration=expected_duration,
            inputs=inputs,
            atomic_output=atomic_output,
        )
        self._active_tasks.add(task_id)
        return task_id

    def cancel_render(self, task_id: str | None = None) -> None:
        q = RenderQueueManager.get_instance()
        for tid in [task_id] if task_id else list(self._active_tasks):
            q.cancel(tid)

    @Slot()
    def cancel(self) -> None:
        self._page_job.cancel()

    def task(self, task_id: str) -> RenderTask | None:
        return RenderQueueManager.get_instance().get_task(task_id)

    def run_ffmpeg(
        self,
        cmd: Sequence[object],
        console: Log | None = None,
        on_done: Callable[[int], object] | None = None,
        btn: Job | None = None,
        *,
        duration: float | None = None,
        output: str | None = None,
        inputs: Sequence[str] = (),
        name: str | None = None,
    ) -> str | None:
        return self.run_ffmpeg_steps(
            [cmd], console, on_done, btn, duration=duration, output=output, inputs=inputs, name=name
        )

    def run_ffmpeg_steps(
        self,
        steps: Sequence[Sequence[object]],
        console: Log | None = None,
        on_done: Callable[[int], object] | None = None,
        btn: Job | None = None,
        *,
        duration: float | None = None,
        output: str | None = None,
        inputs: Sequence[str] = (),
        name: str | None = None,
    ) -> str | None:
        """Queue FFmpeg commands run one after another as one job; the page's job
        (or *btn*) shows its progress, its log (or *console*) what FFmpeg says."""
        cmds = [[str(c) for c in cmd] for cmd in steps]
        if output is None and cmds and cmds[-1] and ff.is_ffmpeg(cmds[-1][0]):
            last = cmds[-1][-1]
            output = (
                last if last not in ("-", "pipe:", "pipe:1") and not last.startswith("-") else ""
            )
        self.log_debug("Queuing: " + " | ".join(ff.format_cmd(c) for c in cmds))
        return self._send_job(
            cmds, console, on_done, btn, duration=duration, output=output, inputs=inputs, name=name
        )

    def run_worker(
        self,
        work: Callable[[TaskContext], object],
        console: Log | None = None,
        on_done: Callable[[int], object] | None = None,
        btn: Job | None = None,
        *,
        output: str = "",
        inputs: Sequence[str] = (),
        name: str | None = None,
    ) -> str | None:
        """Queue Python *work(ctx)* (run on the queue's thread), shown like an FFmpeg job."""

        def worker(_progress: object, _cancel: object, ctx: TaskContext) -> int:
            work(ctx)
            return -1 if ctx.cancelled() else 0

        return self._send_job(
            worker, console, on_done, btn, output=output, inputs=inputs, name=name
        )

    def _send_job(
        self,
        work: Work,
        console: Log | None,
        on_done: Callable[[int], object] | None,
        btn: Job | None,
        *,
        duration: float | None = None,
        output: str | None = None,
        inputs: Sequence[str] = (),
        name: str | None = None,
    ) -> str | None:
        report = _JobReport(
            self,
            console or self._page_log,
            on_done,
            btn if isinstance(btn, Job) else self._page_job,
        )
        report.task_id = self.enqueue_render(
            name or (self.TOOL.value if self.TOOL else "") or "Render",
            output or "",
            work=work,
            hooks=report.hooks(),
            expected_duration=duration,
            inputs=inputs,
        )
        report.job.queued(report.task_id)
        return report.task_id

    # ── afterwards ──────────────────────────────────────────────────────────
    def last_output(self) -> str:
        task = self.last_task
        return task.output_path if task is not None else ""

    def show_result(self, returncode: int, out_path: str = "") -> None:
        """How the job went: done (with the file), or FFmpeg's own error; nothing
        when it was cancelled."""
        task = self.last_task
        status = task.status if task is not None else ("done" if returncode == 0 else "failed")
        if status == "cancelled":
            return
        if returncode == 0 and status == "done":
            if self._shell is not None and hasattr(self._shell, "finished"):
                self._shell.finished(self, out_path)  # a notice with Open / Show in folder
            else:
                msg = f"{t('common.complete')}\n\n{out_path}" if out_path else t("common.complete")
                dialogs.showinfo(t("common.done"), msg)
            if out_path and settings.AUTO_OPEN_OUTPUT.get():
                reveal_file(out_path)
            return
        detail = (
            task.error
            if task is not None and task.error
            else t("common.render_error_msg", code=returncode)
        )
        dialogs.showerror(t("common.render_error_title"), detail)

    @staticmethod
    def open_path(path: str) -> bool:
        return open_in_explorer(path)

    @staticmethod
    def reveal(path: str) -> bool:
        return reveal_file(path)


class _JobReport:
    """While one of a page's jobs runs: its :class:`Job` shows the progress, its
    :class:`Log` the lines, the status bar how it went; *on_done(rc)* at the end."""

    def __init__(
        self, page: Page, console: Log, on_done: Callable[[int], object] | None, job: Job
    ) -> None:
        self._page = page
        self._console = console
        self._on_done = on_done
        self.job = job
        self._started = time.time()
        self.task_id = ""
        self._status(t("app.status.queued"))

    def _status(self, text: str, tone: str = "") -> None:
        shell = self._page.shell()
        if shell is not None and hasattr(shell, "set_status"):
            shell.set_status(text, tone)

    def hooks(self) -> Hooks:
        return Hooks(on_start=self._start, on_progress=self._progress, on_complete=self._complete)

    def _start(self, _task_id: str) -> None:
        self._started = time.time()
        self.job.running()
        self._status(t("app.status.processing"))

    def _progress(self, task_id: str, line: str) -> None:
        self._console.append(line)
        running = self._page.task(task_id)
        if running is not None and running.fraction is not None:
            self.job.running(running.fraction)

    def _complete(self, task_id: str, returncode: int) -> None:
        self.job.done()
        task = self._page.task(task_id)
        status = task.status if task else ("done" if returncode == 0 else "failed")
        seconds = time.time() - self._started
        if status == "done":
            took = (
                f"{seconds:.1f}s" if seconds < 60 else f"{int(seconds // 60)}m {int(seconds % 60)}s"
            )
            self._status(t("app.status.done", elapsed=took), "ok")
        elif status == "cancelled":
            self._status(t_or("common.cancelled", "Cancelled"))
        else:
            self._status(t("app.status.error_code", code=returncode), "bad")
        if status == "failed" and task is not None and task.error:
            self._console.append(task.error, "error")
        self._page.last_task = task
        if self._on_done:
            self._on_done(0 if status == "done" else (returncode or 1))
