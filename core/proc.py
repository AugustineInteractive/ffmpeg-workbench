"""
core/proc.py - the only place the app starts other programs.

Effective Python item 67 (use subprocess; always give a timeout) and Robust
Python ch. 11 (make the right thing the easy thing).  Every child process
goes through :func:`spawn`, which

* closes stdin unless asked, never opens a console window on Windows, and
  puts the child in its own process group so its whole tree can be stopped;
* registers it, so :func:`kill_all` (app exit, the Stop button) reaches it;
* raises :class:`~core.errors.ProgramNotFound` rather than a bare OSError.

:func:`run` is the blocking form.  Its ``timeout`` has no default on purpose:
every caller decides how long is too long (``None`` means "no limit" and has
to be written out).  It can also be cancelled, and returns a frozen
:class:`ProcResult` instead of raising for a non-zero exit code.

    res = proc.run([ffprobe, "-version"], timeout=10)
    if res.ok: ...
"""

from __future__ import annotations

import contextlib
import logging
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import IO, Any, AnyStr, Generic, Literal, cast, overload

from core.errors import Cancelled, ProcessError, ProcessTimeout, ProgramNotFound, StartError
from core.procenv import child_env

__all__ = [
    "DEVNULL",
    "PIPE",
    "STDOUT",
    "Cancelled",
    "Popen",
    "ProcResult",
    "ProcessError",
    "ProcessTimeout",
    "ProgramNotFound",
    "StartError",
    "TimeoutExpired",
    "active_count",
    "forget",
    "kill_all",
    "kill_tree",
    "lines",
    "list2cmdline",
    "low_priority",
    "no_crash_report",
    "queue_job",
    "run",
    "spawn",
]

logger = logging.getLogger("crossfader.proc")

IS_WINDOWS = os.name == "nt"
_CREATE_NEW_PROCESS_GROUP = 0x00000200 if IS_WINDOWS else 0
CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0  # no console window flashing up

_BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
_NICE = 10  # how much nicer a low-priority job's programs are (POSIX)


@dataclass
class _State:
    """This module's state: set as the program runs (one object, no globals)."""

    low: bool = False  # programs started for queue jobs run at low priority
    rewrite: Callable[[list[str]], list[str]] | None = None
    watchdog: subprocess.Popen[bytes] | None = None
    watchdog_tried: bool = False
    win_job: int | None = None  # the Windows job object's handle
    win_job_tried: bool = False


_state = _State()
_job = threading.local()  # .active: this thread is running a queue job
# Set by core.ffmpeg: adjusts an FFmpeg command line just before it starts
# (inputs whose cover picture comes before the video, see ffmpeg.skip_covers)


def set_rewrite(fn: Callable[[list[str]], list[str]] | None) -> None:
    """Have *fn* adjust every command line :func:`spawn` starts (None: none)."""
    _state.rewrite = fn


def low_priority(on: bool) -> None:
    """Run the programs queue jobs start from now on at low priority (*on*),
    so the computer stays responsive during long encodes, or normally."""
    _state.low = on


@contextlib.contextmanager
def queue_job() -> Generator[None]:
    """Mark this thread as running a queue job while inside (see low_priority)."""
    before = getattr(_job, "active", False)
    _job.active = True
    try:
        yield
    finally:
        _job.active = before


def _lowered() -> bool:
    return _state.low and getattr(_job, "active", False)


@contextlib.contextmanager
def no_crash_report() -> Generator[None]:
    """Programs this thread starts while inside aren't reported by the system
    when they crash: a self-test that is expected to crash (on Linux the
    desktop would otherwise pop up a crash notice every time)."""
    before = getattr(_job, "quiet", False)
    _job.quiet = True
    try:
        yield
    finally:
        _job.quiet = before


def _no_core(pid: int) -> None:
    """No core dump for *pid*: on Linux a core limit of exactly 1 byte also stops
    the hand-over to systemd-coredump (and so the desktop's crash notice)."""
    if not sys.platform.startswith("linux"):
        return
    with contextlib.suppress(OSError, ValueError, AttributeError, ImportError):
        import resource

        resource.prlimit(pid, resource.RLIMIT_CORE, (1, 1))


DEVNULL = subprocess.DEVNULL
PIPE = subprocess.PIPE
STDOUT = subprocess.STDOUT
Popen = subprocess.Popen
TimeoutExpired = subprocess.TimeoutExpired
list2cmdline = subprocess.list2cmdline

_ACTIVE: set[subprocess.Popen[Any]] = set()  # threads: any thread adds/removes, under _LOCK
_LOCK = threading.Lock()


@dataclass(frozen=True, slots=True)
class ProcResult(Generic[AnyStr]):
    """What a finished program left behind (text or bytes, as asked for)."""

    argv: tuple[str, ...]
    returncode: int
    stdout: AnyStr
    stderr: AnyStr
    seconds: float

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    def last_error_line(self) -> str:
        """The last non-empty line of stderr (FFmpeg puts the reason there)."""
        text = (
            self.stderr.decode("utf-8", "replace")
            if isinstance(self.stderr, bytes)
            else self.stderr
        )
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        return lines[-1] if lines else f"exited with code {self.returncode}"


def _arg(a: object) -> str:
    """One argument as text: a path object as the path it names."""
    if isinstance(a, os.PathLike):
        return os.fsdecode(os.fspath(cast("os.PathLike[str]", a)))
    return str(a)


def _argv(argv: Sequence[object]) -> list[str]:
    return [_arg(a) for a in argv]


def spawn(
    argv: Sequence[object],
    *,
    stdin: int | IO[Any] | None = DEVNULL,
    stdout: int | IO[Any] | None = None,
    stderr: int | IO[Any] | None = None,
    text: bool = False,
    cwd: str | None = None,
    env: Mapping[str, str] | None = None,
    bufsize: int = -1,
) -> subprocess.Popen[Any]:
    """Start a program (not waiting for it) and register it for :func:`kill_all`."""
    args = _argv(argv)
    if _state.rewrite is not None:
        try:
            args = _state.rewrite(args)
        except Exception:  # a bug in the command hook must not stop the program: it runs unchanged
            logger.warning("command rewrite failed; running it unchanged", exc_info=True)
    kwargs: dict[str, Any] = {
        "stdin": stdin,
        "stdout": stdout,
        "stderr": stderr,
        "cwd": cwd,
        "env": dict(env) if env is not None else child_env(),
        "bufsize": bufsize,
    }
    if text:
        kwargs.update(text=True, encoding="utf-8", errors="replace")
    lowered = _lowered()
    if IS_WINDOWS:
        kwargs["creationflags"] = CREATE_NO_WINDOW | _CREATE_NEW_PROCESS_GROUP
        if lowered:
            kwargs["creationflags"] |= _BELOW_NORMAL_PRIORITY_CLASS
    else:
        kwargs["start_new_session"] = True  # its own group, so kill() reaches its children too
    try:
        proc = subprocess.Popen(args, **kwargs)
    except FileNotFoundError as exc:
        raise ProgramNotFound(f"{os.path.basename(args[0])} was not found") from exc
    except OSError as exc:
        raise StartError(
            f"couldn't start {os.path.basename(args[0])}: {exc.strerror or exc}"
        ) from exc
    if lowered and sys.platform != "win32":
        with contextlib.suppress(OSError):
            os.setpriority(os.PRIO_PROCESS, proc.pid, _NICE)
    if getattr(_job, "quiet", False):
        _no_core(proc.pid)
    with _LOCK:
        _ACTIVE.add(proc)
    _tie(proc)
    return proc


@overload
def run(
    argv: Sequence[object],
    *,
    timeout: float | None,
    text: Literal[True] = ...,
    input: str | None = ...,
    cwd: str | None = ...,
    env: Mapping[str, str] | None = ...,
    cancel: Callable[[], bool] | None = ...,
    merge_stderr: bool = ...,
) -> ProcResult[str]: ...
@overload
def run(
    argv: Sequence[object],
    *,
    timeout: float | None,
    text: Literal[False],
    input: bytes | None = ...,
    cwd: str | None = ...,
    env: Mapping[str, str] | None = ...,
    cancel: Callable[[], bool] | None = ...,
    merge_stderr: bool = ...,
) -> ProcResult[bytes]: ...


def run(
    argv: Sequence[object],
    *,
    timeout: float | None,
    text: bool = True,
    input: str | bytes | None = None,
    cwd: str | None = None,
    env: Mapping[str, str] | None = None,
    cancel: Callable[[], bool] | None = None,
    merge_stderr: bool = False,
) -> ProcResult[Any]:
    """Run a program to the end and collect its output.

    Raises :class:`ProgramNotFound`, :class:`ProcessTimeout` (after stopping
    the program) or :class:`Cancelled` (when *cancel* returns True); a
    non-zero exit code is *not* an exception - check ``result.ok``."""
    start = time.monotonic()
    args = _argv(argv)
    proc = spawn(
        args,
        stdin=PIPE if input is not None else DEVNULL,
        stdout=PIPE,
        stderr=STDOUT if merge_stderr else PIPE,
        text=text,
        cwd=cwd,
        env=env,
    )
    deadline = None if timeout is None else start + timeout
    pending: str | bytes | None = input
    try:
        while True:
            step: float | None = None
            if cancel is not None:
                step = 0.1
            if deadline is not None:
                left = max(0.0, deadline - time.monotonic())
                step = left if step is None else min(step, left)
            try:
                out, err = proc.communicate(pending, timeout=step)
                break
            except subprocess.TimeoutExpired:
                pending = None  # input is sent once; retrying keeps all output
                if cancel is not None and cancel():
                    kill_tree(proc)
                    raise Cancelled("stopped") from None
                if deadline is not None and time.monotonic() >= deadline:
                    kill_tree(proc)
                    raise ProcessTimeout(
                        f"{os.path.basename(args[0])} took longer than "
                        f"{timeout:g} s and was stopped"
                    ) from None
    finally:
        _forget(proc)
    if text:
        return ProcResult[str](
            tuple(args), proc.returncode, out or "", err or "", time.monotonic() - start
        )
    return ProcResult[bytes](
        tuple(args), proc.returncode, out or b"", err or b"", time.monotonic() - start
    )


def lines(child: subprocess.Popen[str]) -> Iterator[str]:
    """Each line *child* writes (started with ``stdout=PIPE, text=True``), until it
    closes its output; then the pipe is closed and the program waited for."""
    out = child.stdout
    if out is None:
        raise ValueError("lines() needs a program started with stdout=PIPE")
    try:
        yield from iter(out.readline, "")
    finally:
        out.close()
        child.wait()
        _forget(child)


# ── When the app itself dies ─────────────────────────────────────────────────
# kill_all() stops every program on a normal exit.  A crash, or the app being
# killed (Task Manager, "Force quit", kill -9), would leave a long render running
# unseen for minutes or hours.  So the programs are also tied to the app:
# * Windows: each goes into a job object that ends its programs when the app's
#   handle to it closes - which Windows does however the app ends;
# * elsewhere: a small watchdog process holds a pipe from the app; when the pipe
#   closes (the app gone, however it went) it stops the programs' process groups.

_WATCHDOG_CODE = r"""
import os, signal, sys, time
groups = set()
for line in sys.stdin:
    line = line.strip()
    if line[:1] in "+-" and line[1:].isdigit():
        (groups.add if line[0] == "+" else groups.discard)(int(line[1:]))
for sig in (signal.SIGTERM, signal.SIGKILL):
    for g in list(groups):
        try:
            os.killpg(g, sig)
        except OSError:
            groups.discard(g)
    if not groups:
        break
    time.sleep(2)
"""

_tie_lock = threading.Lock()


def _tell_watchdog(line: str) -> None:
    """Send *line* to the watchdog, starting it first if need be (POSIX)."""
    with _tie_lock:
        if _state.watchdog is None and not _state.watchdog_tried:
            _state.watchdog_tried = True
            try:
                _state.watchdog = subprocess.Popen(
                    [sys.executable, "-I", "-S", "-c", _WATCHDOG_CODE],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,  # not stopped along with a terminal's programs
                )
            except OSError:
                logger.info("no watchdog for started programs", exc_info=True)
        pipe = _state.watchdog.stdin if _state.watchdog is not None else None
        if pipe is None:
            return
        try:
            pipe.write(line.encode() + b"\n")
            pipe.flush()
        except OSError:
            pass


def _kernel32() -> Any:
    if sys.platform != "win32":
        raise OSError("kernel32 is Windows only")
    import ctypes

    return ctypes.WinDLL("kernel32", use_last_error=True)


def _windows_job() -> int | None:
    """The job object that ends its programs with the app (created once)."""
    if _state.win_job_tried:
        return _state.win_job
    _state.win_job_tried = True
    try:
        import ctypes
        from ctypes import wintypes

        k32 = _kernel32()

        class _Basic(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class _Io(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("r", "w", "o", "rb", "wb", "ob")]

        class _Extended(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", _Basic),
                ("IoInfo", _Io),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        k32.CreateJobObjectW.restype = wintypes.HANDLE
        job = k32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = _Extended()
        # 0x2000: kill on job close; 0x400: a program that crashes just ends (no error box)
        info.BasicLimitInformation.LimitFlags = 0x2000 | 0x400
        if not k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
            k32.CloseHandle(job)
            return None
        _state.win_job = int(job)
    except (OSError, AttributeError, ValueError):
        logger.info("no job object for started programs", exc_info=True)
    return _state.win_job


def _tie(proc: subprocess.Popen[Any]) -> None:
    """Tie *proc* to the app: it ends when the app does, however it ends."""
    try:
        if IS_WINDOWS:
            job = _windows_job()
            if job is not None:
                handle = vars(proc).get("_handle")  # the process handle (Windows' Popen)
                if handle is not None:
                    _kernel32().AssignProcessToJobObject(job, int(handle))
        else:
            _tell_watchdog(f"+{proc.pid}")
    except (OSError, AttributeError, ValueError):
        logger.debug("couldn't tie a program to the app", exc_info=True)


def _untie(proc: subprocess.Popen[Any]) -> None:
    if not IS_WINDOWS and _state.watchdog is not None:
        _tell_watchdog(f"-{proc.pid}")


def _forget(proc: subprocess.Popen[Any] | None) -> None:
    if proc is None:
        return
    with _LOCK:
        if proc not in _ACTIVE:
            return
        _ACTIVE.discard(proc)
    _untie(proc)


def forget(proc: subprocess.Popen[Any]) -> None:
    """Stop tracking *proc* (it has been waited for)."""
    _forget(proc)


def kill_tree(proc: subprocess.Popen[Any] | None, grace: float = 3.0) -> None:
    """Stop *proc* and every child it started: politely first, then by force."""
    if proc is None:
        return
    try:
        if proc.poll() is not None:
            return
        if IS_WINDOWS:
            # A targeted tree kill of this PID only (never "/IM ffmpeg.exe").
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                timeout=10,
                creationflags=CREATE_NO_WINDOW,
                check=False,
            )
        else:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except OSError:
                proc.terminate()
        try:
            proc.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            if IS_WINDOWS:
                proc.kill()
            else:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except OSError:
                    proc.kill()
            proc.wait(timeout=5)
    except (OSError, subprocess.SubprocessError):
        logger.warning("could not stop process %s cleanly", proc.pid, exc_info=True)
        with contextlib.suppress(OSError):
            proc.kill()
    finally:
        _forget(proc)


def kill_all() -> int:
    """Stop every program started through :func:`spawn`.  Returns how many."""
    with _LOCK:
        procs = list(_ACTIVE)
    stopped = 0
    for p in procs:
        if p.poll() is None:
            kill_tree(p, grace=2.0)
            stopped += 1
        _forget(p)
    return stopped


def active_count() -> int:
    """How many started programs are still running."""
    with _LOCK:
        return sum(1 for p in _ACTIVE if p.poll() is None)
