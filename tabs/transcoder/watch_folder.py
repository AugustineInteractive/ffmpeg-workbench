"""
tabs/transcoder/watch_folder.py - Watch Folder: every new file that lands in a
folder is processed automatically, while the app is open.

What to run is a tool with one of its presets (its own or the person's), a job
file, or a custom tab (tabs/kit/what_chooser.py).  The folder is looked at
every couple of seconds (no extra programs or libraries); a new file is used
once its size has stayed the same for a few seconds - so one still being copied
or downloaded is waited for - and hidden, temporary and half-written files, and
the watch's own results, never are (core/automation.py).  Each file becomes its
own job in the Encode Queue (tabs/kit/job_runner.py); the list shows what was
done, and the originals can be moved into a "done" folder afterwards.
"""

from __future__ import annotations

import contextlib
import logging
import os
import time
import tkinter as tk
from tkinter import messagebox

from core import automation as auto
from core import tasks
from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, BaseTab, form_row, make_header
from tabs.kit.job_runner import JobRunner, Outcome, Status, What
from tabs.kit.tktyped import linked_scrollbar
from tabs.kit.what_chooser import WhatChooser
from tabs.widgets import FolderRow, output_box

logger = logging.getLogger("crossfader.watch_folder")

#: How often the folder is looked at (milliseconds).
POLL_MS = 1500
#: The most lines the list keeps.
MAX_ROWS = 500


class WatchFolderTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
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
        self._rows: dict[str, int] = {}  # source -> its line in the list
        self._build_ui()

    # ── Building ──────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        make_header(self, t("tab.watch_folder"), t("watch.subtitle"), icon="👀")
        what = tk.LabelFrame(
            self, text=f"  {t('automation.what_to_run')}  ", padx=px(12), pady=px(8)
        )
        what.pack(fill="x", padx=px(20), pady=px(6))
        self.chooser = WhatChooser(what)
        self.chooser.frame.pack(fill="x")
        self._build_folder()
        self._build_output()
        self._build_controls()
        self._build_list()

    def _build_folder(self) -> None:
        box = tk.LabelFrame(self, text=f"  {t('watch.folder_section')}  ", padx=px(12), pady=px(8))
        box.pack(fill="x", padx=px(20), pady=px(6))
        self.watch_dir_var = tk.StringVar()
        FolderRow(box, t("watch.folder"), self.watch_dir_var, open_button=True).pack(fill="x")
        rows = tk.Frame(box)
        rows.pack(fill="x", pady=px(4, 0))
        self.types_var = tk.StringVar(value=auto.DEFAULT_TYPES)
        types = tk.Entry(rows, textvariable=self.types_var, width=24)
        hint = tk.Label(rows, text=t("watch.types_hint"), fg=CLR["fgdim"], font=(UI_FONT, 8))
        form_row(rows, 0, t("batch.folder_types"), types, hint, label_width=16)
        self.existing_var = tk.BooleanVar(value=False)
        tk.Checkbutton(box, text=t("watch.include_existing"), variable=self.existing_var).pack(
            anchor="w"
        )

    def _build_output(self) -> None:
        box = output_box(self)
        self.out_dir_var = tk.StringVar()
        FolderRow(
            box, t("common.output_folder"), self.out_dir_var, open_button=True,
            fallback=self.last_output,
        ).pack(fill="x")  # fmt: skip
        rows = tk.Frame(box)
        rows.pack(fill="x", pady=px(4, 0))
        self.pattern_var = tk.StringVar(value=auto.DEFAULT_PATTERN)
        entry = tk.Entry(rows, textvariable=self.pattern_var, width=30)
        form_row(rows, 0, t("automation.name_pattern"), entry, label_width=16)
        tk.Label(
            box, text=t("automation.pattern_hint"), fg=CLR["fgdim"], font=(UI_FONT, 8),
            justify="left", anchor="w",
        ).pack(fill="x")  # fmt: skip
        self.move_done_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            box, text=t("watch.move_done", folder=auto.DONE_FOLDER), variable=self.move_done_var
        ).pack(anchor="w")

    def _build_controls(self) -> None:
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=px(20), pady=px(8))
        self.btn_render = self.make_render_btn(bar, t("watch.start"), self.toggle, width=22)
        self.btn_render.pack(side="left")
        self.status = tk.Label(
            bar, text=t("watch.idle"), fg=CLR["fgdim"], font=(UI_FONT, 9), justify="left",
            anchor="w", wraplength=px(560),
        )  # fmt: skip
        self.status.pack(side="left", padx=px(12), fill="x", expand=True)

    def _build_list(self) -> None:
        box = tk.LabelFrame(self, text=f"  {t('watch.done_section')}  ", padx=px(12), pady=px(8))
        box.pack(fill="both", expand=True, padx=px(20), pady=px(0, 10))
        self.list = tk.Listbox(
            box, font=(MONO_FONT, 9), height=8, bg=CLR["bg"], fg=CLR["fg"],
            activestyle="none", exportselection=False,
        )  # fmt: skip
        sb = linked_scrollbar(box, self.list)
        self.list.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    # ── Starting and stopping ─────────────────────────────────────────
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
            messagebox.showwarning(t("tab.watch_folder"), str(exc), parent=self)
            return False
        self._folder, self._out, self._types, self._pattern = folder, out, types, pattern
        self._skip = auto.watch_skips(folder, out)
        self.watcher.start(
            auto.listing(folder, types, self._skip), include_existing=self.existing_var.get()
        )
        if self.runner is not None:
            self.runner.close()
        self.runner = JobRunner(self, what, self._event, enqueue=self.enqueue_render)
        self._what_name = self.chooser.describe()
        self.watching = True
        self.btn_render.configure(text=t("watch.stop"))
        self._line(t("watch.started", folder=folder, what=self._what_name))
        self._show_status()
        self._poll()
        return True

    def stop(self) -> None:
        """Stop watching (files already in the queue carry on)."""
        self.watching = False
        if self._poll_job is not None:
            with contextlib.suppress(tk.TclError):
                self.after_cancel(self._poll_job)
            self._poll_job = None
        if self.runner is not None:
            self.runner.stop()
        self.btn_render.configure(text=t("watch.start"))
        self._line(t("watch.stopped"))
        self._show_status()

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
            start = len(self._rows) + 1
            self.runner.add(
                auto.Target(p, self._out, pattern=self._pattern, n=start + i)
                for i, p in enumerate(ready)
            )
            for p in ready:
                self._show_file(p, t("watch.row_waiting"))
        self._show_status()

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
        self._show_status()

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
        i = self._rows.get(src)
        if i is not None and i < self.list.size():
            self.list.delete(i)
            self.list.insert(i, text)
            return
        self._rows[src] = self.list.size()
        self.list.insert("end", text)
        self.list.see("end")
        if self.list.size() > MAX_ROWS:
            self.list.delete(0)
            self._rows = {k: v - 1 for k, v in self._rows.items() if v > 0}

    def _line(self, text: str) -> None:
        self.list.insert("end", f"{time.strftime('%H:%M:%S')}  {text}")
        self.list.see("end")

    def _show_status(self) -> None:
        if not self.watching:
            self.status.configure(text=t("watch.idle"), fg=CLR["fgdim"])
            return
        arriving = self.watcher.waiting()
        running = self.runner.running if self.runner is not None else 0
        text = t("watch.watching", folder=self._folder)
        if arriving:
            text += "  " + t("watch.arriving", n=arriving)
        if running:
            text += "  " + t("watch.in_queue", n=running)
        self.status.configure(text=text, fg=CLR["accent"])
