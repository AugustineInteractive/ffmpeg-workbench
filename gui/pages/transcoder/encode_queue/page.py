"""gui/pages/transcoder/encode_queue/page.py - Encode Queue

Every job in the render queue (core/queue_manager.py) - from this page or any
other tool - in one list with its state, progress and time; the chosen job's
log; Cancel, Retry, Move up / down, Clear finished; Save / Load queue; low
priority; and what happens when the queue finishes.  Beside it, an encode job
of one's own (codec, quality, size, rate, sound) for a file or a whole folder.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import ClassVar

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import filekinds, settings
from core.i18n import t
from core.outputs import free_name
from core.queue_manager import Hooks, RenderQueueManager, RenderTask
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.page import Log, Page
from gui.kit.var import BooleanVar
from gui.pages.transcoder.encode_queue.parts import JobEditor, QueueFiles, WhenDone
from gui.pages.transcoder.encode_queue.rows import QueueRows

EDITOR_KEYS = (
    "ed_vcodec_var",
    "ed_crf_var",
    "ed_preset_var",
    "ed_res_var",
    "ed_fps_var",
    "ed_acodec_var",
    "ed_abitrate_var",
    "ed_evf_var",
    "ed_eargs_var",
)
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".flv", ".m4v", ".mts", ".m2ts", ".mxf"}


class EncodeQueuePage(Page):
    TOOL = ToolId.ENCODE_QUEUE
    accepted_kinds = ("video",)
    #: 1.4 kept the job editor as ``job`` (a name the Qt page base has taken)
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "job_editor.src": "job.src",
        "job_editor.out": "job.out",
        **{f"job_editor.editor[{k}]": f"job.editor[{k}]" for k in EDITOR_KEYS},
    }

    statsChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._qmgr = RenderQueueManager.get_instance()
        self.rows = QueueRows(self._qmgr)
        self.task_log = Log()
        self.job_editor = JobEditor()
        self.files = QueueFiles(self._qmgr)
        self.low_var = BooleanVar(settings.LOW_PRIORITY_JOBS.get())
        self.when_done = WhenDone(self._qmgr)
        self._stats = ""
        self.low_var.trace_add("write", lambda *_: self._low_toggled())
        self.rows.selectionChanged.connect(self._on_select)
        self._qmgr.register_update_callback(self._refresh)
        self.destroyed.connect(lambda *_: self._qmgr.unregister_update_callback(self._refresh))
        self._refresh()
        self.main_action = self.add_to_queue

    # what the QML shows ────────────────────────────────────────────────────
    def _g_stats(self) -> str:
        return self._stats

    stats = Property(str, _g_stats, notify=statsChanged)  # type: ignore[assignment]

    def on_app_closing(self) -> None:
        self._qmgr.unregister_update_callback(self._refresh)

    def _refresh(self) -> None:
        self.rows.refresh()
        self.when_done.sync()
        active, pending, done, failed = self._qmgr.get_stats()
        self._stats = t(
            "encode_queue.total_tasks_active_active_pending_pending_done",
            total=len(self.rows.ids()),
            active=active,
            pending=pending,
            done=done,
            failed=failed,
        )
        self.statsChanged.emit()

    # ── the chosen job ──────────────────────────────────────────────────────
    def _selected(self) -> RenderTask | None:
        return self._qmgr.get_task(self.rows.selected) if self.rows.selected else None

    def select(self, task_id: str) -> None:
        self.rows.select(task_id)

    def _on_select(self) -> None:
        task = self._selected()
        if task is not None and task.progress:
            self.task_log.clear()
            self.task_log.append(f"[{task.name}]\n{task.progress}")

    @Slot(result=int)
    def retry(self) -> int:
        """Queue the selected failed or cancelled job again - or, with none
        selected, every job that failed.  How many were queued."""
        task = self._selected()
        if task is not None and task.status in ("failed", "cancelled", "skipped"):
            chosen = [task]
        else:
            chosen = [x for x in self._qmgr.get_all_tasks() if x.status == "failed"]
        if not chosen:
            dialogs.showinfo(
                t("encode_queue.nothing_to_retry_title"), t("encode_queue.nothing_to_retry_message")
            )
            return 0
        new = [self._qmgr.retry(x.id, replace=True) for x in chosen]
        if task is not None and new[0] and chosen[0] is task:
            self.rows.selected = new[0]  # the job stays selected
        self._refresh()
        return sum(1 for n in new if n)

    @Slot()
    def move_up(self) -> None:
        self._move(-1)

    @Slot()
    def move_down(self) -> None:
        self._move(1)

    def _move(self, step: int) -> None:
        task = self._selected()
        if task is None or task.status != "pending":
            dialogs.showinfo(
                t("encode_queue.nothing_selected_title"),
                t("encode_queue.choose_a_waiting_job_to_move"),
            )
            return
        if self._qmgr.move(task.id, step):
            self._refresh()

    @Slot()
    def cancel_selected(self) -> None:
        if not self.rows.selected:
            dialogs.showinfo(
                t("encode_queue.nothing_selected_title"), t("encode_queue.nothing_selected_message")
            )
            return
        self._qmgr.cancel(self.rows.selected)

    @Slot()
    def clear_finished(self) -> None:
        self._qmgr.clear_finished()

    @Slot()
    def save_queue(self) -> None:
        self.files.ask_save()

    @Slot()
    def load_queue(self) -> None:
        self.files.ask_load()

    def _low_toggled(self) -> None:
        """Jobs started from now on run at low priority (or normally again)."""
        settings.LOW_PRIORITY_JOBS.set(bool(self.low_var.get()))

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py)."""
        return {
            "add": self.add_to_queue,
            "cancel": self.cancel_selected,
            "clear_finished": self.clear_finished,
        }

    # ── adding encode jobs ───────────────────────────────────────────────────
    def _queue_job(self, src: str, out: str) -> bool:
        j = self.job_editor.read()
        j.src, j.out = src, out
        try:
            cmd = j.build_cmd()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), f"{os.path.basename(src)}:\n{exc}")
            return False
        self.enqueue_render(
            os.path.basename(src),
            output_path=out,
            work=[cmd],
            inputs=[src],
            expected_duration=ff.duration_of(src) or None,
            hooks=Hooks(
                on_progress=self._on_task_progress,
                on_complete=lambda tid, rc, out=out: self._on_task_complete(tid, rc, out),
            ),
        )
        return True

    def load_file(self, path: str) -> bool:
        """A dropped video becomes the source of the job being set up."""
        if filekinds.kind_of(path) != "video":
            return False
        self.job_editor.src.set(path)
        self.job_editor.src_box.flush()
        return True

    @Slot()
    def add_to_queue(self) -> None:
        src = self.job_editor.src.get().strip()
        if not src or not os.path.isfile(src):
            dialogs.showwarning(
                t("encode_queue.no_source_title"), t("encode_queue.no_source_message")
            )
            return
        ext = self.job_editor.default_ext()
        out = self.job_editor.out.get().strip() or self.suggest_output(src, "encoded", ext)
        out = self.confirm_output(out, [src], default_ext=ext)
        if not out:
            return
        self.job_editor.out.set(out)
        self._queue_job(src, out)

    @Slot()
    def add_folder(self) -> None:
        folder = dialogs.ask_directory()
        if folder:
            self.add_folder_of(folder)

    def add_folder_of(self, folder: str) -> int:
        """Every video in *folder* (not this tool's own results) queued; how many."""
        ext = self.job_editor.default_ext()
        count = 0
        taken: set[str] = set()
        for fn in sorted(os.listdir(folder)):
            stem, e = os.path.splitext(fn)
            src = os.path.join(folder, fn)
            if (
                e.lower() not in VIDEO_EXTS
                or stem.endswith("_encoded")
                or ".part" in stem
                or not os.path.isfile(src)
                or os.path.getsize(src) == 0
            ):
                continue  # not a video, or one of this tool's own outputs
            out = free_name(os.path.join(folder, stem + "_encoded" + ext), taken)
            taken.add(os.path.normcase(out))
            if not self._queue_job(src, out):
                break
            count += 1
        if count:
            dialogs.showinfo(
                t("encode_queue.queued"),
                t("encode_queue.count_file_s_added_to_the_render", count=count),
            )
        else:
            dialogs.showwarning(
                t("common.warning"), t("encode_queue.no_video_files_to_add_were_found")
            )
        return count

    def _on_task_progress(self, task_id: str, line: str) -> None:
        if self.rows.selected == task_id:
            self.task_log.append(line)

    def _on_task_complete(self, _task_id: str, returncode: int, out_path: str) -> None:
        if returncode != 0:
            dialogs.showerror(
                t("encode_queue.encode_failed"),
                t(
                    "encode_queue.task_finished_with_error_code_returncode_check",
                    returncode=returncode,
                    out_path=out_path,
                ),
            )
