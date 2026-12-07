"""
shell/queue_watch.py - the window's side of the render queue's life:

* keeps the queue's unfinished jobs on disk while the app runs
  (core/queue_store.py's Journal), and on the next start offers to put back
  the ones a closed (or crashed) app left;
* when the queue finishes, does what the Encode Queue page was told to
  (core/power.py): quit the app, sleep or shut down - after a countdown with
  a Cancel button, and only if every job succeeded.  The choice is used once.
"""

from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox

from core import power, queue_store, tasks
from core.i18n import t
from core.power import WhenDone
from core.queue_manager import RenderQueueManager
from core.queue_run import RunOutcome
from tabs.kit.countdown import Countdown

logger = logging.getLogger("crossfader.shell")

#: (title, "in {seconds} s" message, "do it now" button) for each action
_WORDS = {
    WhenDone.QUIT: ("queue_end.quit_title", "queue_end.quit_in", "queue_end.quit_now"),
    WhenDone.SLEEP: ("queue_end.sleep_title", "queue_end.sleep_in", "queue_end.sleep_now"),
    WhenDone.SHUTDOWN: (
        "queue_end.shutdown_title",
        "queue_end.shutdown_in",
        "queue_end.shutdown_now",
    ),
}
_HELD = {
    WhenDone.QUIT: "queue_end.held_quit",
    WhenDone.SLEEP: "queue_end.held_sleep",
    WhenDone.SHUTDOWN: "queue_end.held_shutdown",
}


class QueueWatch:
    """Built once by the window; *quit_app* closes it, *show_queue* opens the
    Encode Queue page, *set_status* writes in the status bar.  Last time's jobs
    are offered *start_after* ms after it is made (None: when :meth:`start` is called)."""

    def __init__(
        self,
        root: tk.Misc,
        *,
        quit_app: Callable[[], object],
        show_queue: Callable[[], object],
        set_status: Callable[[str], object],
        journal: queue_store.Journal | None = None,
        countdown: int = power.COUNTDOWN_SECONDS,
        start_after: int | None = 500,
    ) -> None:
        self._root = root
        self._quit, self._show_queue, self._set_status = quit_app, show_queue, set_status
        self._queue = RenderQueueManager.get_instance()
        self.journal = journal or queue_store.Journal()
        self._keeping = self.journal.claim()  # False: another window keeps it
        self._left = self.journal.left_over() if self._keeping else []
        self._countdown_seconds = countdown
        self.countdown: Countdown | None = None
        self._closing = False
        self._queue.run.on_drained(self.queue_finished)
        self._started = False
        if start_after is not None:
            root.after(start_after, self.start)  # once the window is up

    # ── Unfinished jobs from last time ────────────────────────────────────────
    def start(self) -> None:
        """Offer last session's unfinished jobs, then start keeping this one's."""
        if not self._keeping or self._closing or self._started:
            return
        self._started = True
        left, self._left = self._left, []
        if left:
            self._offer(left)
        self._queue.register_update_callback(self._keep)
        self._keep()

    def _offer(self, left: list[queue_store.SavedJob]) -> None:
        if not messagebox.askyesno(
            t("queue_end.restore_title"),
            t("queue_end.restore_message", count=len(left)),
            parent=self._root,
        ):
            self.journal.discard()
            return
        report = queue_store.restore(left, self._queue)
        self._show_queue()
        if report.skipped:
            messagebox.showwarning(
                t("queue_end.restore_title"),
                t(
                    "encode_queue.skipped_missing",
                    count=len(report.skipped),
                    names="\n".join(report.skipped[:10]),
                ),
                parent=self._root,
            )

    def _keep(self) -> None:
        if not self._closing:
            self.journal.update(self._queue.get_all_tasks())

    def closing(self) -> None:
        """The app is closing: keep the unfinished jobs as they are now (the
        jobs being stopped are not "cancelled" by the person), and stop acting."""
        if self._keeping and self._started and not self._closing:  # (not before the offer)
            self.journal.update(self._queue.get_all_tasks())
        self._closing = True
        self._queue.unregister_update_callback(self._keep)
        self._queue.run.remove(self.queue_finished)
        if self.countdown is not None:
            self.countdown.cancel()

    # ── When the queue finishes ───────────────────────────────────────────────
    def queue_finished(self, outcome: RunOutcome) -> None:
        action = self._queue.run.when_done
        if self._closing or action is WhenDone.NOTHING or self.countdown is not None:
            return
        if not power.should_act(action, outcome.failed, outcome.cancelled):
            self._queue.set_when_done(WhenDone.NOTHING)  # used once
            messagebox.showwarning(
                t("queue_end.held_title"),
                t(_HELD[action], failed=outcome.failed, cancelled=outcome.cancelled),
                parent=self._root,
            )
            return
        title, message, now = _WORDS[action]
        self.countdown = Countdown(
            self._root,
            title=t(title),
            message=lambda seconds: t(message, seconds=seconds),
            now_label=t(now),
            seconds=self._countdown_seconds,
            on_done=lambda: self._go(action),
            on_cancel=lambda: self._called_off(action),
            keep_going=lambda: self._still_wanted(action),
        )

    def _still_wanted(self, action: WhenDone) -> bool:
        """The countdown stops if new jobs are queued, or the choice is changed."""
        return self._queue.run.when_done is action and not self._queue.active_tasks()

    def _called_off(self, action: WhenDone) -> None:
        self.countdown = None
        if self._queue.run.when_done is action:
            self._queue.set_when_done(WhenDone.NOTHING)  # used once
        self._set_status(t("queue_end.called_off"))

    def _go(self, action: WhenDone) -> None:
        self.countdown = None
        self._queue.set_when_done(WhenDone.NOTHING)  # used once
        if action is WhenDone.QUIT:
            self._quit()
            return
        tasks.submit(
            lambda: power.act(action),
            on_error=lambda exc: self._failed(action, exc),
            name="power",
        )

    def _failed(self, action: WhenDone, exc: BaseException) -> None:
        logger.warning("%s failed: %s", action, exc)
        key = "queue_end.sleep_failed" if action is WhenDone.SLEEP else "queue_end.shutdown_failed"
        messagebox.showerror(t("queue_end.held_title"), t(key, error=exc), parent=self._root)
