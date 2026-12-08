"""
core/notify.py - Tell the user when a long job finishes while they are away.

Only fires when the main window is not focused and the ``notify_on_complete``
setting is on.  Linux: ``notify-send`` (any freedesktop notification server);
macOS: ``osascript``; Windows: flashes the taskbar button.  The window says
whether it has focus, and flashes itself, through :data:`window`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.queue_manager import RenderTask

import logging
import os
import shutil
import sys

from core import APP_NAME, settings
from core import proc as _proc

logger = logging.getLogger("crossfader.notify")


def _enabled() -> bool:
    if os.environ.get("CROSSFADER_NO_NOTIFY") == "1":
        return False
    return settings.NOTIFY_ON_COMPLETE.get()


@dataclass
class Window:
    """What the window tells this module: whether it is in front, and how to
    draw the eye to itself (a flashing taskbar button)."""

    focused: Callable[[], bool] = lambda: False
    alert: Callable[[], None] = lambda: None


#: set by the window when it opens (gui/app.py); without one, nothing is in front
window = Window()


def _window_focused() -> bool:
    try:
        return window.focused()
    except Exception:  # a notification is a nicety: never let it affect the job
        logger.debug("_window_focused: best-effort step failed", exc_info=True)
        return True


def desktop_notify(title: str, body: str, *, urgency: str = "normal") -> None:
    try:
        from core.paths import resource_path
        from core.procenv import child_env

        icon = resource_path("assets", "icons", "app_128.png")
        if sys.platform.startswith("linux") and shutil.which("notify-send"):
            _proc.spawn(
                [
                    "notify-send",
                    f"--app-name={APP_NAME}",
                    f"--urgency={urgency}",
                    f"--icon={icon}",
                    title,
                    body,
                ],
                stdin=_proc.DEVNULL,
                stdout=_proc.DEVNULL,
                stderr=_proc.DEVNULL,
                env=child_env(),
            )
        elif sys.platform == "darwin":

            def esc(s: str) -> str:
                return s.replace("\\", "\\\\").replace('"', '\\"')

            _proc.spawn(
                [
                    "osascript",
                    "-e",
                    f'display notification "{esc(body)}" with title "{esc(title)}"',
                ],
                stdin=_proc.DEVNULL,
                stdout=_proc.DEVNULL,
                stderr=_proc.DEVNULL,
            )
        elif sys.platform.startswith("win"):
            window.alert()
    except Exception as exc:  # a notification is a nicety: never let it affect the job
        logger.debug("notification failed: %s", exc, exc_info=True)


def job_finished(task: RenderTask) -> None:
    """Called by the render queue (on a worker thread) when a task ends."""
    if not _enabled() or task.status == "cancelled":
        return

    def _go() -> None:
        if _window_focused():
            return
        name = os.path.basename(task.output_path) if task.output_path else task.name
        if task.status == "done":
            desktop_notify("Render finished", f"{task.name}: {name}")
        else:
            desktop_notify(
                "Render failed",
                f"{task.name}: {(task.error or '').splitlines()[0][:120]}",
                urgency="critical",
            )

    try:
        from core import ui

        ui.call_soon(_go)
    except Exception:  # a notification is a nicety: never let it affect the job
        logger.debug("job_finished: best-effort step failed", exc_info=True)
