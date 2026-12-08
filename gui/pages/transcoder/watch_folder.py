"""gui/pages/transcoder/watch_folder.py - Watch Folder

Every new file that lands in a folder is processed automatically, while the app
is open.  What to run is a tool with one of its presets (its own or the
person's) or a job file (gui/kit/what_chooser.py).  The folder is looked at every
couple of seconds; a new file is used once its size has stayed the same for a
few seconds - so one still being copied or downloaded is waited for - and
hidden, temporary and half-written files, and the watch's own results, never are
(core/automation.py).  Each file becomes its own job in the render queue
(gui/kit/job_runner.py); the list shows what was done, and the originals can be
moved into a "done" folder afterwards.
"""

from __future__ import annotations

import logging
import os
import time

from PySide6.QtCore import Property, Signal, Slot

from core import automation as auto
from core import tasks, ui
from core.i18n import t
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.job_runner import JobRunner, Outcome, Status, What
from gui.kit.page import FolderBox, Page
from gui.kit.var import BooleanVar, StringVar
from gui.kit.what_chooser import WhatChooser

logger = logging.getLogger("crossfader.watch_folder")

#: How often the folder is looked at (milliseconds).
POLL_MS = 1500
#: The most lines the list keeps.
MAX_ROWS = 500


class WatchFolderPage(Page):
    TOOL = ToolId.WATCH_FOLDER

    shownChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.watcher = auto.Watcher()
        self.runner: JobRunner | None = None
        self.watching = False
        self._looking = False
        self._poll_job: str | None = None
        self._folder = ""
        self._out = ""
        self._pattern = auto.DEFAULT_PATTERN
        self._what_name = ""
        self._types: frozenset[str] = frozenset()
        self._skip: tuple[str, ...] = ()
        self._rows: list[str] = []  # the list's lines
        self._row_of: dict[str, int] = {}  # source -> its line in the list
        self.chooser = WhatChooser()
        self.watch_dir_var = StringVar()
        self.watch_dir_var_box = FolderBox(self.watch_dir_var)
        self.types_var = StringVar(auto.DEFAULT_TYPES)
        self.existing_var = BooleanVar(False)
        self.out_dir_var = StringVar()
        self.out_dir_var_box = FolderBox(self.out_dir_var)
        self.pattern_var = StringVar(auto.DEFAULT_PATTERN)
        self.move_done_var = BooleanVar(False)
        self.main_action = self.toggle

    # what the QML shows ────────────────────────────────────────────────────
    def _g_rows(self) -> list[str]:
        return self._rows

    def _g_status(self) -> str:
        if not self.watching:
            return t("watch.idle")
        arriving = self.watcher.waiting()
        running = self.runner.running if self.runner is not None else 0
        text = t("watch.watching", folder=self._folder)
        if arriving:
            text += "  " + t("watch.arriving", n=arriving)
        if running:
            text += "  " + t("watch.in_queue", n=running)
        return text

    def _g_watching(self) -> bool:
        return self.watching

    def _g_move_text(self) -> str:
        return t("watch.move_done", folder=auto.DONE_FOLDER)

    rows = Property("QVariantList", _g_rows, notify=shownChanged)  # type: ignore[assignment]
    status = Property(str, _g_status, notify=shownChanged)  # type: ignore[assignment]
    active = Property(bool, _g_watching, notify=shownChanged)  # type: ignore[assignment]
    moveText = Property(str, _g_move_text, constant=True)  # type: ignore[assignment]

    # ── Starting and stopping ─────────────────────────────────────────
    @Slot()
    def toggle(self) -> None:
        if self.watching:
            self.stop()
        else:
            self.start()

    def _settings(self) -> tuple[What, str, str, frozenset[str], str]:
        """What to run, the folder, where results go, which files, the name pattern."""
        what = self.chooser.what()
        folder, out = self.watch_dir_var.get().strip(), self.out_dir_var.get().strip()
        auto.check_folders(folder, out)
        types = auto.parse_types(self.types_var.get())
        pattern = auto.check_pattern(self.pattern_var.get())
        return what, os.path.abspath(folder), os.path.abspath(out), types, pattern

    def start(self) -> bool:
        """Begin watching (a warning says what's missing instead)."""
        try:
            what, folder, out, types, pattern = self._settings()
            os.makedirs(out, exist_ok=True)
        except (ValueError, OSError) as exc:
            dialogs.showwarning(t("tab.watch_folder"), str(exc))
            return False
        self._folder, self._out, self._types, self._pattern = folder, out, types, pattern
        self._skip = auto.watch_skips(folder, out)
        self.watcher.start(
            auto.listing(folder, types, self._skip), include_existing=self.existing_var.get()
        )
        if self.runner is not None:
            self.runner.close()
        self.runner = JobRunner(what, self._event, enqueue=self.enqueue_render)
        self._what_name = self.chooser.describe()
        self.watching = True
        self._line(t("watch.started", folder=folder, what=self._what_name))
        self._poll()
        return True

    def stop(self) -> None:
        """Stop watching (files already in the queue carry on)."""
        self.watching = False
        if self._poll_job is not None:
            ui.after_cancel(self._poll_job)
            self._poll_job = None
        if self.runner is not None:
            self.runner.stop()
        self._line(t("watch.stopped"))

    def on_app_closing(self) -> None:
        if self.watching:
            self.stop()
        super().on_app_closing()

    # ── Looking ───────────────────────────────────────────────────────
    def _poll(self) -> None:
        self._poll_job = None
        if not self.watching:
            return
        if not self._looking:
            self._looking = True
            folder, types, skip = self._folder, self._types, self._skip
            tasks.submit(
                lambda: auto.listing(folder, types, skip),
                on_done=self._looked, on_error=self._look_failed, name="watch folder",
            )  # fmt: skip
        self._poll_job = self.after(POLL_MS, self._poll)

    def _looked(self, files: dict[str, tuple[int, float]]) -> None:
        self._looking = False
        if not self.watching or self.runner is None:
            return
        ready = self.watcher.update(files, time.monotonic())
        if ready:
            start = len(self._row_of) + 1
            self.runner.add(
                auto.Target(p, self._out, pattern=self._pattern, n=start + i)
                for i, p in enumerate(ready)
            )
            for p in ready:
                self._show_file(p, t("watch.row_waiting"))
        self.shownChanged.emit()

    def _look_failed(self, exc: BaseException) -> None:
        self._looking = False
        if self.watching and not os.path.isdir(self._folder):
            self.stop()
            self._line(t("watch.folder_gone", folder=self._folder))
            return
        logger.debug("watch folder: looking failed: %s", exc)

    # ── What happened ─────────────────────────────────────────────────
    def _event(self, o: Outcome) -> None:
        src = o.target.src
        if o.status is Status.QUEUED:
            self.watcher.made(o.output)
            self._show_file(src, t("watch.row_queued", out=os.path.basename(o.output)))
        elif o.status is Status.DONE:
            moved = self._move_done(src)
            key = "watch.row_done_moved" if moved else "watch.row_done"
            self._show_file(src, t(key, out=os.path.basename(o.output)))
        elif o.status is Status.CANCELLED:
            self._show_file(src, t("watch.row_cancelled"))
        else:
            lines = [ln for ln in o.message.strip().splitlines() if ln.strip()]
            self._show_file(src, t("watch.row_failed", why=lines[-1] if lines else "?"))

    def _move_done(self, src: str) -> bool:
        if not self.move_done_var.get():
            return False
        try:
            auto.move_to_done(src, os.path.join(os.path.dirname(src), auto.DONE_FOLDER))
        except OSError as exc:
            self._line(t("watch.move_failed", file=os.path.basename(src), why=exc))
            return False
        return True

    def _show_file(self, src: str, what: str) -> None:
        text = f"{time.strftime('%H:%M:%S')}  {os.path.basename(src)}  {what}"
        i = self._row_of.get(src)
        if i is not None and i < len(self._rows):
            self._rows[i] = text
        else:
            self._row_of[src] = len(self._rows)
            self._rows.append(text)
            if len(self._rows) > MAX_ROWS:
                del self._rows[0]
                self._row_of = {k: v - 1 for k, v in self._row_of.items() if v > 0}
        self.shownChanged.emit()

    def _line(self, text: str) -> None:
        self._rows.append(f"{time.strftime('%H:%M:%S')}  {text}")
        self.shownChanged.emit()
