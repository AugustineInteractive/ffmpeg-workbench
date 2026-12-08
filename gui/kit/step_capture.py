"""gui/kit/step_capture.py - one press of a tool page's main button, with the render
queue switched off: what it would have queued is kept (gui/kit/step_mode.py
points the page's ``enqueue_render`` at a list), what it said is noted."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from core import tasks, ui
from gui.kit import dialogs
from gui.kit.page import Page

logger = logging.getLogger("crossfader.builder")

_SAYING = ("showwarning", "showerror", "showinfo")


@dataclass
class Captured:
    """What a tool would have queued: *cmds* (FFmpeg commands) or *run* (its
    Python job), writing *output*."""

    cmds: list[list[str]] | None
    run: Any
    output: str
    name: str


class Capture:
    """Run *page*'s main action once; *done(captured, said)* with the first thing
    it queued (into *captured*), or None and what it said instead.  *quiet*: its
    messages are noted, not shown."""

    def __init__(
        self,
        page: Page,
        captured: list[Captured],
        done: Callable[[Captured | None, str], object],
        quiet: bool,
    ) -> None:
        self.page, self.captured, self.done, self.quiet = page, captured, done, quiet
        self.said: list[str] = []
        self.mark = len(page.log.lines())
        self.started = time.monotonic()

    def _told(self, show: Callable[..., Any]) -> Callable[..., Any]:
        def told(title: str = "", message: str = "", **kw: Any) -> Any:
            self.said.append(str(message or title))
            if self.quiet:
                return None
            return show(title, message, **kw)

        return told

    def start(self) -> None:
        originals = {n: getattr(dialogs, n) for n in _SAYING}
        for n, fn in originals.items():
            setattr(dialogs, n, self._told(fn))
        try:
            action = self.page.main_action
            if action is not None:
                action()
            else:
                self.page.render()
        except Exception as exc:  # the tool's own bug: logged, and shown as the step's message
            logger.exception("step %s: its main action failed", type(self.page).__name__)
            self.said.append(str(exc))
        finally:
            for n, fn in originals.items():
                setattr(dialogs, n, fn)
        self._wait()

    def _wait(self) -> None:
        """Some tools check things in the background before queueing: wait for them."""
        waited = time.monotonic() - self.started
        if self.captured:
            self._finish(self.captured[0])
        elif self.said or waited > 30 or (tasks.busy() == 0 and waited > 3):
            self._finish(None)
        else:
            ui.after(100, self._wait)

    def _finish(self, found: Captured | None) -> None:
        self.page.job.done()  # "queued" - it wasn't
        if found is not None:
            # "Rendering..." - it wasn't; the tool's lines may arrive a moment later
            ui.after(300, self._forget_lines)
        self.done(found, "\n".join(s for s in self.said if s))

    def _forget_lines(self) -> None:
        log = self.page.log
        kept = log.lines()[: self.mark]
        log.clear()
        for line in kept:
            log.append(line)


__all__ = ["Capture", "Captured"]
