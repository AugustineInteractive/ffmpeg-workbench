"""
tabs/transcoder/encode_queue/parts.py - two parts of the Encode Queue page:

* :class:`QueueFiles` - Save queue… / Load queue… (core/queue_store.py);
* :class:`WhenDoneRow` - what happens when the queue finishes: nothing, quit
  the app, sleep or shut down (core/power.py; the window does it,
  shell/queue_watch.py).
"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox

from core import power, queue_store
from core.i18n import t
from core.power import WhenDone
from core.queue_manager import RenderQueueManager
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit import dialogs
from tabs.kit.widgets import ChoiceBox


class QueueFiles:
    """The Save queue… and Load queue… buttons, in a row of their own."""

    def __init__(self, parent: tk.Misc, queue: RenderQueueManager, owner: tk.Misc) -> None:
        self._queue = queue
        self._owner = owner  # the page: dialogs belong to it
        row = tk.Frame(parent)
        row.pack(fill="x", padx=px(4), pady=px(0, 6))
        for text, command in (
            (t("encode_queue.save_queue_button"), self.ask_save),
            (t("encode_queue.load_queue_button"), self.ask_load),
        ):
            tk.Button(
                row, text=text, bg=CLR["panel"], fg=CLR["fg"], font=(UI_FONT, 9), command=command
            ).pack(side="left", padx=px(4))

    def ask_save(self) -> str:
        """Ask where, and save every job that can be.  The file saved ("" if none)."""
        shot = queue_store.snapshot(self._queue.get_all_tasks())
        if not shot.jobs:
            messagebox.showinfo(
                t("encode_queue.nothing_to_save_title"),
                "\n\n".join(
                    [t("encode_queue.nothing_to_save_message"), *self._left_out(shot.left_out)]
                ),
                parent=self._owner,
            )
            return ""
        path = dialogs.ask_save(
            "encode-queue.json",
            kind="queue",
            defaultextension=".json",
            title=t("encode_queue.save_queue_title"),
            parent=self._owner,
        )
        if not path:
            return ""
        return path if self.save(path, shot) else ""

    def save(self, path: str, shot: queue_store.Snapshot) -> bool:
        try:
            queue_store.save(path, shot.jobs)
        except OSError as exc:
            messagebox.showerror(
                t("encode_queue.save_queue_title"),
                t("encode_queue.save_failed", error=exc),
                parent=self._owner,
            )
            return False
        lines = [
            t("encode_queue.saved_message", count=len(shot.jobs), name=os.path.basename(path)),
            *self._left_out(shot.left_out),
        ]
        messagebox.showinfo(t("encode_queue.saved_title"), "\n\n".join(lines), parent=self._owner)
        return True

    @staticmethod
    def _left_out(count: int) -> list[str]:
        return [t("encode_queue.left_out", count=count)] if count else []

    def ask_load(self) -> queue_store.RestoreReport | None:
        path = dialogs.ask_open(
            "queue", title=t("encode_queue.load_queue_title"), parent=self._owner
        )
        return self.load(path) if path else None

    def load(self, path: str) -> queue_store.RestoreReport | None:
        """Put the jobs saved in *path* in the queue, and say what happened."""
        try:
            jobs = queue_store.load(path)
        except queue_store.QueueFileError as exc:
            messagebox.showerror(t("encode_queue.load_failed_title"), str(exc), parent=self._owner)
            return None
        if not jobs:
            messagebox.showinfo(
                t("encode_queue.loaded_title"), t("encode_queue.empty_file"), parent=self._owner
            )
            return None
        report = queue_store.restore(jobs, self._queue)
        lines = [
            t(
                "encode_queue.loaded_message",
                queued=report.queued,
                done=report.done,
                failed=report.failed,
            )
        ]
        if report.skipped:
            lines.append(
                t(
                    "encode_queue.skipped_missing",
                    count=len(report.skipped),
                    names="\n".join(report.skipped[:10]),
                )
            )
        show = messagebox.showwarning if report.skipped else messagebox.showinfo
        show(t("encode_queue.loaded_title"), "\n\n".join(lines), parent=self._owner)
        return report


class WhenDoneRow:
    """ "When the queue finishes:" and its choice, which the queue keeps (one
    choice for the whole app; it goes back to "Do nothing" once used)."""

    def __init__(self, parent: tk.Misc, queue: RenderQueueManager) -> None:
        self._queue = queue
        row = tk.Frame(parent)
        row.pack(fill="x", padx=px(8), pady=px(2, 0))
        tk.Label(row, text=t("encode_queue.when_done_label")).pack(side="left")
        self.box = ChoiceBox(
            row,
            {
                WhenDone.NOTHING: t("encode_queue.when_done.nothing"),
                WhenDone.QUIT: t("encode_queue.when_done.quit"),
                WhenDone.SLEEP: t("encode_queue.when_done.sleep"),
                WhenDone.SHUTDOWN: t("encode_queue.when_done.shutdown"),
            },
            queue.run.when_done,
            width=24,
            on_change=self._chosen,
        )
        self.box.pack(side="left", padx=px(6))
        tk.Label(
            parent,
            text=t("encode_queue.when_done_hint", seconds=power.COUNTDOWN_SECONDS),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
            wraplength=px(420),
            justify="left",
        ).pack(anchor="w", padx=px(8))

    def _chosen(self, action: WhenDone) -> None:
        self._queue.set_when_done(action)

    def choose(self, action: WhenDone) -> None:
        """Pick *action* as a person would."""
        self.box.value = action
        self._chosen(action)

    def sync(self) -> None:
        """Show the queue's choice (it changes back to "Do nothing" once used)."""
        if self.box.value is not self._queue.run.when_done:
            self.box.value = self._queue.run.when_done
