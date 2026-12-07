"""
core/power.py - what happens when the render queue finishes: nothing, quit the
app, put the computer to sleep or shut it down.

The Encode Queue page sets the choice (on the queue, ``RenderQueueManager.when_done``);
the window counts down and then calls :func:`act`.  Only this module knows the
system commands:

* Linux: ``systemctl suspend`` / ``systemctl poweroff`` (``loginctl`` if
  systemctl is missing or refuses).  Other programs' sleep blocks are respected.
* Windows: sleep through ``SetSuspendState`` (PowerShell; ``rundll32
  powrprof.dll`` as the fallback), shut down with ``shutdown /s /t 0``.
* macOS: ``pmset sleepnow``; shut down by asking System Events (apps get the
  usual chance to save).

Nothing happens unless every job of the run succeeded (:func:`should_act`).
The tests set ``CROSSFADER_NO_POWER``: then :func:`act` never starts a program.
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
from collections.abc import Callable, Sequence
from enum import StrEnum

from core import proc
from core.errors import ProcessError

logger = logging.getLogger("crossfader.power")

#: How long the window waits (with a Cancel button) before acting
COUNTDOWN_SECONDS = 60
_TIMEOUT = 60  # seconds a power command may take to answer


class WhenDone(StrEnum):
    """What to do once every job in the queue has finished."""

    NOTHING = "nothing"
    QUIT = "quit"
    SLEEP = "sleep"
    SHUTDOWN = "shutdown"

    @property
    def is_power(self) -> bool:
        """Sleep and shut down act on the computer, not just the app."""
        return self in (WhenDone.SLEEP, WhenDone.SHUTDOWN)


class PowerError(ProcessError):
    """The computer could not be put to sleep or shut down."""


def should_act(action: WhenDone, failed: int, cancelled: int) -> bool:
    """Whether *action* goes ahead after a run of jobs: never when nothing was
    chosen, and never when a job failed or was cancelled."""
    return action is not WhenDone.NOTHING and failed == 0 and cancelled == 0


_WIN_SLEEP = (
    "Add-Type -AssemblyName System.Windows.Forms; "
    "[void][System.Windows.Forms.Application]::SetSuspendState('Suspend', $false, $false)"
)


def commands_for(action: WhenDone, system: str | None = None) -> list[list[str]]:
    """The commands that do *action* on *system* (``sys.platform`` style),
    best first; empty for the app's own choices (Nothing, Quit)."""
    system = system or sys.platform
    if not action.is_power:
        return []
    sleep = action is WhenDone.SLEEP
    if system == "win32":
        if sleep:
            return [
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", _WIN_SLEEP],
                ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
            ]
        return [["shutdown", "/s", "/t", "0"]]
    if system == "darwin":
        if sleep:
            return [["pmset", "sleepnow"]]
        return [["osascript", "-e", 'tell application "System Events" to shut down']]
    verb = "suspend" if sleep else "poweroff"
    return [["systemctl", verb], ["loginctl", verb]]


def _run_command(argv: Sequence[str]) -> str:
    """Run one power command; "" when it worked, otherwise why it didn't."""
    if os.environ.get("CROSSFADER_NO_POWER"):
        logger.warning("power commands are switched off here: %s not run", argv[0])
        return "switched off (CROSSFADER_NO_POWER)"
    program = shutil.which(argv[0])
    if program is None:
        return f"{argv[0]} was not found"
    try:
        result = proc.run([program, *argv[1:]], timeout=_TIMEOUT)
    except ProcessError as exc:
        return str(exc)
    return "" if result.ok else result.last_error_line()


def act(
    action: WhenDone,
    *,
    system: str | None = None,
    run: Callable[[Sequence[str]], str] | None = None,
) -> None:
    """Put the computer to sleep or shut it down (*action*).  Tries each
    command for this system in turn; :class:`PowerError` if none worked.
    Runs programs: call it off the UI thread (``tasks.submit``)."""
    commands = commands_for(action, system)
    if not commands:
        raise ValueError(f"{action} is not something the computer does")
    runner = run or _run_command
    reasons: list[str] = []
    for argv in commands:
        logger.info("%s: running %s", action, argv[0])
        reason = runner(argv)
        if not reason:
            return
        logger.warning("%s: %s failed: %s", action, argv[0], reason)
        reasons.append(f"{os.path.basename(argv[0])}: {reason}")
    raise PowerError("; ".join(reasons))
