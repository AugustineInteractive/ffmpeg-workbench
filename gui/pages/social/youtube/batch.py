"""gui/pages/social/youtube/batch.py - the batch queue: many links, downloaded
one after another with the current "Save as"."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from functools import partial

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import proc as _proc
from core import tasks
from core import ytdlp as ytdlp_core
from core.errors import ProcessError
from core.i18n import t
from core.ops import youtube as yto
from gui.kit import dialogs
from gui.kit.var import StringVar
from gui.pages.social.youtube.runner import ProgressRow, Runner
from gui.pages.social.youtube.shared import Say, downloads_folder

logger = logging.getLogger("crossfader.social.youtube")


class BatchQueue(QObject):
    """Paste links, queue them, download them all with the current "Save as"
    (*argv* makes each one's command; *remember* keeps each downloaded one in the
    history).  Hidden until Batch mode is pressed."""

    page_part = True
    changed = Signal()

    def __init__(
        self,
        *,
        runner: Runner,
        progress: ProgressRow,
        say: Say,
        remember: Callable[[str, str, str, str], object],
        argv: Callable[[str], Callable[[str], list[str]]],
    ) -> None:
        super().__init__()
        self._runner = runner
        self._progress = progress
        self._say = say
        self._remember = remember  # (title, duration, link, file): kept in the history
        self._argv = argv
        self.running = False
        self.visible = False
        self.rows: list[list[str]] = []  # [title, link, status]
        self._typed = StringVar()

    def _g_rows(self) -> list[list[str]]:
        return [list(r) for r in self.rows]

    def _g_running(self) -> bool:
        return self.running

    def _g_visible(self) -> bool:
        return self.visible

    def _g_typed(self) -> QObject:
        return self._typed

    queued = Property("QVariantList", _g_rows, notify=changed)  # type: ignore[assignment]
    busy = Property(bool, _g_running, notify=changed)  # type: ignore[assignment]
    shown = Property(bool, _g_visible, notify=changed)  # type: ignore[assignment]
    typedVar = Property(QObject, _g_typed, constant=True)  # type: ignore[assignment]

    @Slot()
    def toggle(self) -> None:
        self.visible = not self.visible
        self.changed.emit()

    def queue(self, url: str) -> None:
        self.rows.append(["-", url, "Queued"])
        self.changed.emit()

    @Slot()
    def add_typed(self) -> None:
        for url in [ln.strip() for ln in self._typed.get().splitlines() if ln.strip()]:
            self.queue(url)
        self._typed.set("")

    @Slot()
    def clear(self) -> None:
        self.rows = []
        self.changed.emit()

    @Slot()
    def download_all(self) -> None:
        if not self.rows:
            dialogs.showwarning(t("common.warning"), t("youtube.add_urls_to_the_queue_first"))
            return
        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            dialogs.showerror(t("common.error"), t("youtube.install_yt_dlp_first"))
            return
        try:
            argv = self._argv(ytdlp)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        self.running = True
        self._runner.cancel_requested = False
        self.changed.emit()
        links = [(i, row[1]) for i, row in enumerate(self.rows)]
        tasks.submit(partial(self._work, links, ytdlp, argv))

    def _show(self, item: int, status: str, title: str | None = None) -> None:
        """*status* (and *title*) in row *item*; its link stays."""
        if item < len(self.rows):
            row = self.rows[item]
            self.rows[item] = [title if title is not None else row[0], row[1], status]
            self.changed.emit()

    def _work(
        self, links: list[tuple[int, str]], ytdlp: str, argv: Callable[[str], list[str]]
    ) -> None:
        """Worker thread: each queued link in turn."""
        later = self._runner.later
        folder = downloads_folder()
        for item, url in links:
            if not self.running:
                break
            if not url:
                continue
            later(self._show, item, "Fetching…")
            title = _title_of(ytdlp, url)
            later(self._show, item, "Downloading…", title)
            try:
                cmd = argv(url)
            except OSError as exc:
                from core import network as _net

                self._say(_net.explain_error(exc), "error")
                break
            cmd += yto.output_args(os.path.join(folder, "%(title)s.%(ext)s"), url)
            rc = self._runner.run(cmd, url, batch=True)
            later(self._show, item, "✔ Done" if rc == 0 else f"✘ Error ({rc})", title)
            if rc == 0:
                later(self._remember, title, "-", url, folder)
        later(self._finished)

    @Slot()
    def stop(self) -> None:
        self.running = False
        try:
            self._runner.stop()
        except OSError:
            logger.debug("stop: best-effort step failed", exc_info=True)
        self._say(t("youtube.batch_stopped"), "warn")
        self.changed.emit()

    def _finished(self) -> None:
        self.running = False
        self._progress.show(0, "Batch complete.")
        self._say(t("youtube.batch_download_finished"), "success")
        self.changed.emit()


def _title_of(ytdlp: str, url: str) -> str:
    """Worker thread: a queued link's title, quickly ("-" when it can't be had)."""
    from core import network as _net

    try:
        r = _proc.run(yto.title_argv(ytdlp, url), timeout=20, env=_net.subprocess_env(url=url))
        if r.returncode == 0:
            return r.stdout.strip().splitlines()[0][:60]
    except (ProcessError, OSError, ValueError, IndexError):
        logger.debug("_title_of: best-effort step failed", exc_info=True)
    return "-"
