"""
tabs/transcoder/encode_queue/tab.py  ─  Global Render Queue Dashboard
======================================================================
Live view of every task in the RenderQueueManager - whether submitted from
this tab or any other tab in the app.

Left panel  - queue treeview (all tasks, live-refreshed), Save / Load queue and
              "When the queue finishes" (parts.py)
Right panel - job settings editor for queueing new encode jobs from here
"""

from __future__ import annotations

import contextlib
import os
import time
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, scrolledtext, ttk
from typing import TYPE_CHECKING

from core import ffmpeg as ff
from core import settings
from core.i18n import t, t_or
from core.ops import encode_queue as eq
from core.queue_manager import Hooks, RenderQueueManager
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, BaseTab, make_header
from tabs.kit import dialogs
from tabs.kit.tktyped import add_pane, linked_scrollbar
from tabs.transcoder.encode_queue.parts import QueueFiles, WhenDoneRow
from tabs.widgets import FileRow, SaveRow, scroll_body, side_by_side

if TYPE_CHECKING:
    from core.queue_manager import RenderTask

RESOLUTIONS = ["Source", "3840x2160", "2560x1440", "1920x1080", "1280x720", "854x480", "640x360"]


def _fmt_elapsed(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f}s"
    m, s = divmod(int(seconds), 60)
    return f"{m}m {s:02d}s"


def progress_text(task: RenderTask) -> str:
    """What the Progress column shows: a bar and percentage while it runs (the
    raw FFmpeg log line it used to show meant nothing to most people)."""
    status = task.status
    if status == "pending":
        return "Waiting"
    if status == "done":
        return "▰" * 10 + "  Finished"
    if status == "cancelled":
        return "Cancelled"
    if status == "failed":
        return "Failed - " + (task.error.splitlines()[0][:60] if task.error else "see the log")
    if status == "skipped":
        return t("encode_queue.skipped_progress", reason=task.error[:80])
    if task.fraction is None:
        return "Working…"
    filled = round(task.fraction * 10)
    text = "▰" * filled + "▱" * (10 - filled) + f"  {task.fraction * 100:.0f}%"
    if task.eta is not None and task.fraction < 1:
        text += f" · {_fmt_elapsed(task.eta)} left"
    return text


# ─────────────────────────────────────────────────────────────────────────────
#  EncodeQueueTab
# ─────────────────────────────────────────────────────────────────────────────


class JobEditor:
    """The right-hand panel: a job's source, output and encode settings, and the
    buttons that add it (or a whole folder of them) to the queue."""

    def __init__(
        self, parent: tk.Misc, *, add: Callable[[], object], add_folder: Callable[[], object]
    ) -> None:
        self.editor: dict[str, tk.StringVar] = {}  # the fields, by name
        tk.Label(
            parent,
            text=t("encode_queue.editor_section"),
            font=(UI_FONT, 9, "bold"),
            fg=CLR["fgdim"],
        ).pack(anchor="w", padx=px(8), pady=px(6, 2))

        self.editor_frame = scroll_body(parent)

        ef = self.editor_frame

        # Source / output
        self.src = tk.StringVar()
        FileRow(
            ef,
            t("encode_queue.source_label"),
            self.src,
            width=16,
            label_width=12,
            on_change=self._source_chosen,
        ).pack(fill="x", padx=px(10), pady=px(4))

        self.out = tk.StringVar()
        out_row = SaveRow(ef, t("encode_queue.output_label"), self.out)
        out_row.entry.config(width=12)  # a narrow panel: the box still stretches to fill it
        out_row.pack(fill="x", padx=px(10), pady=px(4))
        self._build_editor_fields(ef)
        self._build_editor_buttons(ef, add, add_folder)

    def _build_editor_fields(self, ef: tk.Frame) -> None:
        """Codec, quality and the other encode settings, and extra filters and arguments."""
        # Codec / quality fields
        fields = [
            (t("encode_queue.video_codec"), "ed_vcodec_var", eq.VIDEO_CODECS, "libx264"),
            (t("common.crf"), "ed_crf_var", None, "18"),
            (t("common.preset"), "ed_preset_var", eq.PRESETS, "fast"),
            (t("common.resolution"), "ed_res_var", RESOLUTIONS, "Source"),
            (
                t("batch_joiner.lbl_fps"),
                "ed_fps_var",
                ["Source", "23.976", "24", "25", "29.97", "30", "50", "60"],
                "Source",
            ),
            (
                t_or("encode_queue.audio_codec", "Audio codec:"),
                "ed_acodec_var",
                eq.AUDIO_CODECS,
                "aac",
            ),
            (
                t_or("encode_queue.audio_bitrate", "Audio bitrate:"),
                "ed_abitrate_var",
                ["64k", "96k", "128k", "192k", "256k", "320k"],
                "192k",
            ),
        ]
        for label, attr, choices, default in fields:
            var = tk.StringVar(value=default)
            self.editor[attr] = var
            f = tk.Frame(ef)
            f.pack(fill="x", padx=px(10), pady=px(4))
            tk.Label(f, text=label, width=14, anchor="e").pack(side="left")
            if choices:
                ttk.Combobox(f, textvariable=var, values=choices, state="readonly", width=18).pack(
                    side="left", padx=px(4)
                )
            else:
                tk.Entry(f, textvariable=var, width=8, relief="flat").pack(side="left", padx=px(4))

        for label, attr in [
            (t_or("encode_queue.extra_vf", "Extra -vf:"), "ed_evf_var"),
            (t_or("encode_queue.extra_args", "Extra args:"), "ed_eargs_var"),
        ]:
            var = tk.StringVar()
            self.editor[attr] = var
            f = tk.Frame(ef)
            f.pack(fill="x", padx=px(10), pady=px(4))
            tk.Label(f, text=label, width=14, anchor="e").pack(side="left")
            tk.Entry(f, textvariable=var, width=22, relief="flat").pack(
                side="left", fill="x", expand=True, padx=px(4)
            )

    @staticmethod
    def _build_editor_buttons(
        ef: tk.Frame, add: Callable[[], object], add_folder: Callable[[], object]
    ) -> None:
        """Add to queue, and add a whole folder."""
        # Submit button
        tk.Button(
            ef,
            text=t("encode_queue.add_to_queue_button"),
            bg=CLR["green"],
            fg="black",
            font=(UI_FONT, 10, "bold"),
            command=add,
        ).pack(pady=px(10), padx=px(10), fill="x")

        # Add folder button
        tk.Button(
            ef,
            text=t("encode_queue.add_folder_button"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            font=(UI_FONT, 9),
            command=add_folder,
        ).pack(pady=px(0, 6), padx=px(10), fill="x")

    def _source_chosen(self, path: str) -> None:
        if path and not self.out.get():
            self.out.set(os.path.splitext(path)[0] + "_encoded.mp4")

    def default_ext(self) -> str:
        return eq.DEFAULT_EXT.get(self.editor["ed_vcodec_var"].get(), ".mp4")

    def read(self) -> eq.EncodeJob:
        """The job as set up (its source and output are the queue's to set)."""
        j = eq.EncodeJob()
        j.vcodec = self.editor["ed_vcodec_var"].get()
        j.crf = self.editor["ed_crf_var"].get()
        j.preset = self.editor["ed_preset_var"].get()
        j.resolution = self.editor["ed_res_var"].get()
        j.fps = self.editor["ed_fps_var"].get()
        j.acodec = self.editor["ed_acodec_var"].get()
        j.abitrate = self.editor["ed_abitrate_var"].get()
        j.extra_vf = self.editor["ed_evf_var"].get()
        j.extra_args = self.editor["ed_eargs_var"].get()
        return j


class EncodeQueueTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._editor_job: eq.EncodeJob | None = None
        self._selected_task_id: str | None = None
        self._qmgr = RenderQueueManager.get_instance()
        self._build_ui()

        # Wire to global queue
        self._qmgr.register_update_callback(self._refresh_queue_tree)
        self.bind("<Destroy>", self._closing, add="+")
        self._refresh_queue_tree()

    # ═══════════════════════════════════════════════════════════════════════
    def _build_ui(self) -> None:
        # Header
        make_header(self, t("tab.encode_queue"), t("encode_queue.subtitle"), icon="📋")

        # Paned layout
        paned = side_by_side(self)

        left = tk.Frame(paned, width=px(540))
        add_pane(paned, left, px(340))
        right = tk.Frame(paned, width=px(480))
        add_pane(paned, right, px(320))

        self._build_queue_panel(left)
        self.job = JobEditor(right, add=self._add_to_queue, add_folder=self._add_folder)

    # ── Queue list panel ──────────────────────────────────────────────────
    def _build_queue_panel(self, parent: tk.Misc) -> None:
        tk.Label(
            parent, text=t("encode_queue.queue_section"), font=(UI_FONT, 9, "bold"), fg=CLR["fgdim"]
        ).pack(anchor="w", padx=px(8), pady=px(6, 2))

        cols = ("status", "name", "output", "elapsed", "progress")
        # the list and its scroll bar in a frame of their own: packed straight into
        # *parent*, everything packed after them landed between the two
        listing = tk.Frame(parent)
        listing.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(
            listing, columns=cols, show="headings", selectmode="browse", height=6
        )
        for col, txt, w, stretch in [
            ("status", t("encode_queue.status_col"), 72, False),
            ("name", t("encode_queue.task_col"), 140, True),
            ("output", t("encode_queue.output_col"), 120, True),
            ("elapsed", t("encode_queue.elapsed_col"), 70, False),
            ("progress", t("encode_queue.progress_col"), 150, True),
        ]:
            self.tree.heading(col, text=txt)
            self.tree.column(col, width=px(w), stretch=stretch)

        self.tree.tag_configure("done", foreground="#4CAF50")
        self.tree.tag_configure("failed", foreground="#F44336")
        self.tree.tag_configure("cancelled", foreground="#888888")
        self.tree.tag_configure("active", foreground="#4FC3F7")
        self.tree.tag_configure("pending", foreground="#EEEEEE")
        self.tree.tag_configure("skipped", foreground="#FFB74D")

        tsb = linked_scrollbar(listing, self.tree)
        tsb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        self._build_control_buttons(parent)
        self._build_order_buttons(parent)
        self.files = QueueFiles(parent, self._qmgr, self)
        self.low_var = tk.BooleanVar(value=settings.LOW_PRIORITY_JOBS.get())
        tk.Checkbutton(
            parent,  # a line of its own: a long sentence in some languages
            text=t("encode_queue.low_priority"),
            variable=self.low_var,
            command=self._low_toggled,
        ).pack(anchor="w", padx=px(8))
        self.when_done = WhenDoneRow(parent, self._qmgr)

        # Stats label
        self._stats_lbl = tk.Label(parent, text="", fg=CLR["fgdim"], font=(UI_FONT, 9))
        self._stats_lbl.pack(anchor="w", padx=px(8))

        # Console for selected task's last progress
        tk.Label(
            parent,
            text=t("encode_queue.task_log_section"),
            font=(UI_FONT, 9, "bold"),
            fg=CLR["fgdim"],
        ).pack(anchor="w", padx=px(8), pady=px(6, 2))
        self.console = scrolledtext.ScrolledText(
            parent, height=7, bg=CLR["console_bg"], fg="#00FF88", font=(MONO_FONT, 8)
        )
        self.console.pack(fill="x", padx=px(4), pady=px(4))

    def _build_control_buttons(self, parent: tk.Misc) -> None:
        """Cancel the selected job; clear the finished ones."""
        btn_f = tk.Frame(parent)
        btn_f.pack(fill="x", padx=px(4), pady=px(6))
        self._btn_cancel = tk.Button(
            btn_f,
            text=t("encode_queue.cancel_button"),
            bg=CLR["red"],
            fg="white",
            font=(UI_FONT, 9, "bold"),
            command=self._cancel_selected,
        )
        self._btn_cancel.pack(side="left", padx=px(4))
        tk.Button(
            btn_f,
            text=t("encode_queue.clear_finished_button"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            font=(UI_FONT, 9),
            command=self._clear_finished,
        ).pack(side="left", padx=px(4))

    def _build_order_buttons(self, parent: tk.Misc) -> None:
        """Retry what failed; move a waiting job sooner or later."""
        row = tk.Frame(parent)
        row.pack(fill="x", padx=px(4), pady=px(0, 6))
        for text, command in (
            (t("encode_queue.retry_button"), self.retry),
            (t("encode_queue.move_up_button"), self.move_up),
            (t("encode_queue.move_down_button"), self.move_down),
        ):
            tk.Button(
                row, text=text, bg=CLR["panel"], fg=CLR["fg"], font=(UI_FONT, 9), command=command
            ).pack(side="left", padx=px(4))

    def _selected(self) -> RenderTask | None:
        sel = self.tree.selection()
        return self._qmgr.get_task(sel[0]) if sel else None

    def retry(self) -> int:
        """Queue the selected failed or cancelled job again - or, with none
        selected, every job that failed.  How many were queued."""
        task = self._selected()
        if task is not None and task.status in ("failed", "cancelled", "skipped"):
            chosen = [task]
        else:
            chosen = [x for x in self._qmgr.get_all_tasks() if x.status == "failed"]
        if not chosen:
            messagebox.showinfo(
                t("encode_queue.nothing_to_retry_title"),
                t("encode_queue.nothing_to_retry_message"),
                parent=self,
            )
            return 0
        new = [self._qmgr.retry(x.id, replace=True) for x in chosen]
        if task is not None and new[0] and chosen[0] is task:
            self._selected_task_id = new[0]  # the job stays selected
        self._refresh_queue_tree()
        return sum(1 for n in new if n)

    def move_up(self) -> None:
        self._move(-1)

    def move_down(self) -> None:
        self._move(1)

    def _move(self, step: int) -> None:
        task = self._selected()
        if task is None or task.status != "pending":
            messagebox.showinfo(
                t("encode_queue.nothing_selected_title"),
                t("encode_queue.choose_a_waiting_job_to_move"),
                parent=self,
            )
            return
        if self._qmgr.move(task.id, step):
            self._selected_task_id = task.id  # stays chosen, to move again
            self._refresh_queue_tree()

    def _low_toggled(self) -> None:
        """Jobs started from now on run at low priority (or normally again)."""
        settings.LOW_PRIORITY_JOBS.set(self.low_var.get())

    # ── eq.EncodeJob editor panel ─────────────────────────────────────────────────
    # ═══════════════════════════════════════════════════════════════════════
    #  Queue tree refresh  (called by RenderQueueManager update callback)
    # ═══════════════════════════════════════════════════════════════════════
    def _closing(self, event: tk.Event) -> None:
        if event.widget is self:  # (not one of its children)
            self._qmgr.unregister_update_callback(self._refresh_queue_tree)

    def _refresh_queue_tree(self) -> None:
        if not self.winfo_exists():  # an update asked for just before the page closed
            return
        tasks = self._qmgr.get_all_tasks()

        # Preserve selection
        sel_id = self._selected_task_id

        self.tree.delete(*self.tree.get_children())
        for task in tasks:
            elapsed = ""
            if task.started_at:
                end = task.finished_at or time.time()
                elapsed = _fmt_elapsed(end - task.started_at)

            progress = progress_text(task)
            out_name = os.path.basename(task.output_path) if task.output_path else "-"

            self.tree.insert(
                "",
                tk.END,
                iid=task.id,
                values=(task.status.upper(), task.name, out_name, elapsed, progress),
                tags=(task.status,),
            )

        # Re-select
        if sel_id:
            with contextlib.suppress(tk.TclError):
                self.tree.selection_set(sel_id)

        self.when_done.sync()
        # Stats
        active, pending, done, failed = self._qmgr.get_stats()
        total = len(tasks)
        self._stats_lbl.config(
            text=t(
                "encode_queue.total_tasks_active_active_pending_pending_done",
                total=total,
                active=active,
                pending=pending,
                done=done,
                failed=failed,
            )
        )

    def _on_tree_select(self, _event: object = None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        self._selected_task_id = sel[0]
        # Show latest progress in console
        tasks = self._qmgr.get_all_tasks()
        for task in tasks:
            if task.id == self._selected_task_id:
                if task.progress:
                    self.console.delete("1.0", tk.END)
                    self.console.insert(tk.END, f"[{task.name}]\n{task.progress}\n")
                break

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py; tabs/kit/contracts.py HasHotkeys)."""
        return {
            "add": self._add_to_queue,
            "cancel": self._cancel_selected,
            "clear_finished": self._clear_finished,
        }

    def _cancel_selected(self) -> None:
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo(
                t("encode_queue.nothing_selected_title"), t("encode_queue.nothing_selected_message")
            )
            return
        self._qmgr.cancel(sel[0])

    def _clear_finished(self) -> None:
        self._qmgr.clear_finished()

    # ═══════════════════════════════════════════════════════════════════════
    #  Editor: add new encode jobs
    # ═══════════════════════════════════════════════════════════════════════
    def _queue_job(self, src: str, out: str) -> bool:
        j = self.job.read()
        j.src, j.out = src, out
        try:
            cmd = j.build_cmd()
        except ValueError as exc:
            messagebox.showwarning(
                t("common.warning"), f"{os.path.basename(src)}:\n{exc}", parent=self
            )
            return False
        self.enqueue_render(
            os.path.basename(src),
            output_path=out,
            work=[cmd],
            inputs=[src],
            expected_duration=ff.duration_of(src) or None,
            hooks=Hooks(
                on_progress=lambda tid, line: self._on_task_progress(tid, line),
                on_complete=lambda tid, rc, out=out: self._on_task_complete(tid, rc, out),
            ),
        )
        return True

    def load_file(self, path: str) -> bool:
        """A dropped video becomes the source of the job being set up."""
        if dialogs.kind_of(path) != "video":
            return False
        self.job.src.set(path)
        return True

    def _add_to_queue(self) -> None:
        src = self.job.src.get().strip()
        if not src or not os.path.isfile(src):
            messagebox.showwarning(
                t("encode_queue.no_source_title"), t("encode_queue.no_source_message"), parent=self
            )
            return
        out = self.job.out.get().strip() or self.suggest_output(
            src, "encoded", self.job.default_ext()
        )
        out = self.confirm_output(out, [src], default_ext=self.job.default_ext())
        if not out:
            return
        self.job.out.set(out)
        self._queue_job(src, out)

    def _add_folder(self) -> None:
        from core.outputs import free_name

        folder = dialogs.askdirectory()
        if not folder:
            return
        exts = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".flv", ".m4v", ".mts", ".m2ts", ".mxf"}
        ext = self.job.default_ext()
        count = 0
        taken: set[str] = set()
        for fn in sorted(os.listdir(folder)):
            stem, e = os.path.splitext(fn)
            src = os.path.join(folder, fn)
            if (
                e.lower() not in exts
                or stem.endswith("_encoded")
                or ".part" in stem
                or not os.path.isfile(src)
                or os.path.getsize(src) == 0
            ):
                continue  # not a video, or one of this tool's own outputs
            out = free_name(os.path.join(folder, stem + "_encoded" + ext), taken)
            taken.add(os.path.normcase(out))
            if self._queue_job(src, out):
                count += 1
            else:
                break
        if count:
            messagebox.showinfo(
                t("encode_queue.queued"),
                t("encode_queue.count_file_s_added_to_the_render", count=count),
                parent=self,
            )
        else:
            messagebox.showwarning(
                t("common.warning"), t("encode_queue.no_video_files_to_add_were_found"), parent=self
            )

    def _on_task_progress(self, task_id: str, line: str) -> None:
        if self._selected_task_id == task_id:
            try:
                self.console.insert(tk.END, line + "\n")
                self.console.see(tk.END)
            except tk.TclError:
                pass

    def _on_task_complete(self, task_id: str, returncode: int, out_path: str) -> None:
        if returncode != 0:
            messagebox.showerror(
                t("encode_queue.encode_failed"),
                t(
                    "encode_queue.task_finished_with_error_code_returncode_check",
                    returncode=returncode,
                    out_path=out_path,
                ),
            )
