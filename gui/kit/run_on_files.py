"""gui/kit/run_on_files.py - the Batch Processor's "Run a tool, preset or job file":
what to run (gui/kit/what_chooser.py), how the results are named, and the run
itself - each file its own job in the render queue (gui/kit/job_runner.py), with
a line in the page's log for each.  (Tk's tabs/kit/run_on_files.py.)"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from PySide6.QtCore import Property, QObject

from core import automation as auto
from core.i18n import t
from gui.kit.job_runner import JobRunner, Outcome, Status
from gui.kit.var import StringVar
from gui.kit.what_chooser import WhatChooser

Log = Callable[[str], object]


def _last_line(text: str) -> str:
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else "?"


class RunOnFiles(QObject):
    """*page* queues the jobs (its ``enqueue_render``, so its Cancel reaches them).
    QML: the chooser (``page.parts.tools`` → ``chooser``) and ``pattern_var``."""

    page_part = True

    def __init__(self, page: Any) -> None:
        super().__init__()
        self.page = page
        self.chooser = WhatChooser()
        self.pattern_var = StringVar(auto.DEFAULT_PATTERN)
        self.runner: JobRunner | None = None
        self._log: Log = lambda _line: None
        self._total = 0
        self._ended = 0
        self._made = 0

    def _g_chooser(self) -> QObject:
        return self.chooser

    def _g_pattern(self) -> QObject:
        return self.pattern_var

    qmlChooser = Property(QObject, _g_chooser, constant=True)  # type: ignore[assignment]
    patternVar = Property(QObject, _g_pattern, constant=True)  # type: ignore[assignment]

    @property
    def busy(self) -> bool:
        r = self.runner
        return r is not None and (r.preparing or r.running > 0)

    def run(
        self,
        files: Sequence[str],
        out_dir: str,
        subdirs: Mapping[str, str],
        *,
        skip_done: bool,
        log: Log,
    ) -> str:
        """Queue every file of *files* (results into *out_dir*, in their own
        subfolders from *subdirs*); "" when started, else the reason it can't."""
        if self.busy:
            return t("automation.still_running")
        try:
            what = self.chooser.what()
            pattern = auto.check_pattern(self.pattern_var.get())
        except ValueError as exc:
            return str(exc)
        targets = [
            auto.Target(f, os.path.join(out_dir, subdirs.get(f, "")), pattern=pattern, n=i + 1)
            for i, f in enumerate(files)
        ]
        self._log, self._total, self._ended, self._made = log, len(targets), 0, 0
        if self.runner is not None:
            self.runner.close()
        self.runner = JobRunner(
            what, self._event, enqueue=self.page.enqueue_render, skip_done=skip_done
        )
        log(t("automation.batch_start", n=len(targets), what=self.chooser.describe()))
        self.runner.add(targets)
        return ""

    def stop(self) -> None:
        """Set no more files up; the page cancels the jobs already queued."""
        if self.runner is not None:
            self.runner.stop()

    def _event(self, o: Outcome) -> None:
        name = os.path.basename(o.target.src)
        if o.status is Status.QUEUED:
            self._log(t("automation.line_queued", file=name, out=os.path.basename(o.output)))
            return
        self._ended += 1
        if o.status is Status.DONE:
            self._made += 1
            self._log(t("automation.line_done", out=os.path.basename(o.output)))
        elif o.status is Status.SKIPPED:
            self._log(t("automation.line_skipped", file=name, why=o.message))
        elif o.status is Status.CANCELLED:
            self._log(t("automation.line_cancelled", file=name))
        else:
            self._log(t("automation.line_failed", file=name, why=_last_line(o.message)))
        if self._ended >= self._total:
            self._log(t("automation.batch_end", made=self._made, n=self._total))
