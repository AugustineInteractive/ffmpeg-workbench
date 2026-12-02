"""
core/awake.py - keep the computer from going to sleep while jobs run.

A long render or a queue of them can stop half way when the computer goes to
sleep on its own.  :func:`held` keeps it awake while inside; any number of
jobs (threads) may hold it at once, and it is let go when the last one ends.

    with awake.held():
        run_the_job()

* Windows: ``SetThreadExecutionState`` on a small thread of its own (the
  request belongs to the thread that made it).
* Linux: ``systemd-inhibit --what=sleep`` running ``cat``, which reads a pipe
  only this process holds.  Closing the pipe ends it - and so does the app
  ending in any way, even a crash, so the computer is never kept awake by a
  program left behind.
* Anywhere else (or with neither available) nothing happens.

Only sleeping is stopped: the screen still turns off and locks as usual.
"""

from __future__ import annotations

import contextlib
import logging
import shutil
import sys
import threading
from collections.abc import Callable, Generator

from core import APP_NAME, proc, tasks

logger = logging.getLogger("crossfader.awake")

__all__ = ["held", "holding"]

_WHY = "Saving a video"
_ES_CONTINUOUS = 0x80000000
_ES_SYSTEM_REQUIRED = 0x00000001

Release = Callable[[], None]

_lock = threading.Lock()
_holders = [0]  # how many held() are open (under _lock)
_release: list[Release | None] = [None]  # lets the computer sleep again (under _lock)


@contextlib.contextmanager
def held() -> Generator[None]:
    """Keep the computer awake while inside."""
    with _lock:
        _holders[0] += 1
        if _holders[0] == 1:
            _release[0] = _start()
    try:
        yield
    finally:
        with _lock:
            _holders[0] -= 1
            if _holders[0] == 0:
                release, _release[0] = _release[0], None
                if release is not None:
                    release()


def holding() -> bool:
    """Whether the computer is being kept awake right now."""
    with _lock:
        return _release[0] is not None


def _start() -> Release | None:
    try:
        if sys.platform == "win32":
            return _windows()
        return _linux()
    except Exception:  # never let this stop a job
        logger.warning("couldn't keep the computer awake", exc_info=True)
        return None


def _windows() -> Release | None:
    if sys.platform != "win32":
        return None
    import ctypes

    api = ctypes.windll.kernel32.SetThreadExecutionState
    api.argtypes, api.restype = [ctypes.c_uint32], ctypes.c_uint32  # flags past int32
    set_state: Callable[[int], int] = api
    done = threading.Event()
    ready = threading.Event()
    ok = [False]

    def keep() -> None:
        ok[0] = bool(set_state(_ES_CONTINUOUS | _ES_SYSTEM_REQUIRED))
        ready.set()
        done.wait()
        set_state(_ES_CONTINUOUS)

    tasks.start_service(keep, name="awake")
    ready.wait(timeout=5)
    if not ok[0]:
        done.set()
        return None
    return done.set


def _linux() -> Release | None:
    inhibit = shutil.which("systemd-inhibit")
    cat = shutil.which("cat")
    if not inhibit or not cat:
        return None
    child = proc.spawn(
        [inhibit, "--what=sleep", f"--who={APP_NAME}", f"--why={_WHY}", "--mode=block", cat],
        stdin=proc.PIPE,
        stdout=proc.DEVNULL,
        stderr=proc.DEVNULL,
    )
    proc.forget(child)  # not a job: the Stop button and "jobs running" leave it alone

    def release() -> None:
        with contextlib.suppress(OSError, ValueError):
            if child.stdin is not None:
                child.stdin.close()  # cat ends, and with it the block
        try:
            child.wait(timeout=5)
        except proc.TimeoutExpired:
            proc.kill_tree(child)

    return release
