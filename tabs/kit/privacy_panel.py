"""Settings > Privacy: whether the app keeps a log, whether custom tabs may run
the person's own Python code, and deleting files so they can't simply be read
back (the logs unless other files or a folder are chosen; core/shred.py)."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core import logs, settings, tasks
from core.i18n import t
from core.paths import log_dir
from core.scaling import px
from core.shred import Result, files_in, shred
from tabs.base_tab import CLR, UI_FONT


class PrivacyPanel(ttk.Frame):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        body = tk.Frame(self)
        body.pack(fill="both", expand=True, padx=px(14), pady=px(12))
        self._build_switches(body)
        self._build_shred(body)

    def _build_switches(self, body: tk.Frame) -> None:
        self.keep_var = tk.BooleanVar(value=settings.KEEP_LOGS.get())
        tk.Checkbutton(
            body,
            text=t("privacy.keep_logs"),
            variable=self.keep_var,
            anchor="w",
            command=self._keep_changed,
        ).pack(anchor="w")
        tk.Label(
            body,
            text=t("privacy.keep_logs_hint"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
            justify="left",
            wraplength=px(640),
        ).pack(anchor="w", padx=px(24))
        self.python_var = tk.BooleanVar(value=settings.CUSTOM_PYTHON.get())
        tk.Checkbutton(
            body,
            text=t("privacy.allow_python"),
            variable=self.python_var,
            anchor="w",
            command=self._python_changed,
        ).pack(anchor="w", pady=px(10, 0))
        tk.Label(
            body,
            text=t("privacy.allow_python_hint"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
            justify="left",
            wraplength=px(640),
        ).pack(anchor="w", padx=px(24))
        self.status = tk.Label(body, text="", anchor="w")
        self.status.pack(fill="x", pady=px(6, 0))

    def _build_shred(self, body: tk.Frame) -> None:
        box = tk.LabelFrame(body, text=f" {t('privacy.shred_title')} ", padx=px(12), pady=px(8))
        box.pack(fill="x", pady=px(14, 0))
        tk.Label(
            box,
            text=t("privacy.shred_hint"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
            justify="left",
            wraplength=px(640),
        ).pack(anchor="w")
        self.targets: list[str] = []  # empty: the logs
        self.target_lbl = tk.Label(box, text="", anchor="w", justify="left", wraplength=px(640))
        self.target_lbl.pack(fill="x", pady=px(6))
        bar = tk.Frame(box)
        bar.pack(fill="x")
        for text, then in (
            (t("privacy.choose_files"), self.choose_files),
            (t("privacy.choose_folder"), self.choose_folder),
            (t("privacy.back_to_logs"), self.use_logs),
        ):
            tk.Button(bar, text=text, relief="flat", cursor="hand2", command=then).pack(
                side="left", padx=px(0, 6)
            )
        self.shred_btn = tk.Button(
            bar,
            text=t("privacy.shred_now"),
            font=(UI_FONT, 10, "bold"),
            fg=CLR["red"],
            cursor="hand2",
            command=self.shred_now,
        )
        self.shred_btn.pack(side="right")
        self._show_targets()

    # ── the switches ─────────────────────────────────────────────────
    def _keep_changed(self) -> None:
        on = bool(self.keep_var.get())
        settings.KEEP_LOGS.set(on)
        logs.set_keeping(on)
        self.status.config(text=t("privacy.logs_on") if on else t("privacy.logs_off"))

    def _python_changed(self) -> None:
        on = bool(self.python_var.get())
        if on and not messagebox.askyesno(
            t("privacy.allow_python"), t("privacy.allow_python_ask"), parent=self
        ):
            self.python_var.set(False)
            return
        settings.CUSTOM_PYTHON.set(on)
        self.status.config(text=t("privacy.python_saved"))

    # ── secure delete ────────────────────────────────────────────────
    def choose_files(self) -> None:
        picked = filedialog.askopenfilenames(parent=self, title=t("privacy.choose_files"))
        if picked:
            self.targets = list(picked)
            self._show_targets()

    def choose_folder(self) -> None:
        picked = filedialog.askdirectory(
            parent=self, title=t("privacy.choose_folder"), mustexist=True
        )
        if picked:
            self.targets = [picked]
            self._show_targets()

    def use_logs(self) -> None:
        self.targets = []
        self._show_targets()

    def chosen(self) -> list[str]:
        """What will be deleted: the chosen files or folder, else every log file."""
        return self.targets or logs.log_files()

    def _show_targets(self) -> None:
        files = files_in(self.chosen())
        if not self.targets:
            text = t("privacy.target_logs", n=len(files), folder=log_dir())
        elif len(self.targets) == 1:
            text = t("privacy.target_one", path=self.targets[0], n=len(files))
        else:
            text = t("privacy.target_many", n=len(files))
        self.target_lbl.config(text=text)

    def shred_now(self) -> None:
        paths = self.chosen()
        files = files_in(paths)
        if not files:
            self.status.config(text=t("privacy.nothing_to_shred"))
            return
        if not messagebox.askyesno(
            t("privacy.shred_title"),
            t("privacy.shred_ask", n=len(files)),
            icon="warning",
            parent=self,
        ):
            return
        logs_too = not self.targets or any(
            os.path.abspath(p).startswith(os.path.abspath(log_dir())) for p in files
        )
        if logs_too:
            logs.set_keeping(False)  # the open log file is let go first
        self.shred_btn.config(state="disabled")

        def done(result: Result) -> None:
            if logs_too and settings.KEEP_LOGS.get():
                logs.set_keeping(True)
            self.shred_btn.config(state="normal")
            text = t("privacy.shredded", n=result.files)
            if result.failed:
                text += "\n" + t(
                    "privacy.shred_failed",
                    n=len(result.failed),
                    first=f"{result.failed[0][0]}: {result.failed[0][1]}",
                )
            self.status.config(text=text, fg=CLR["red"] if result.failed else CLR["green"])
            self._show_targets()

        tasks.submit(lambda: shred(paths), on_done=done, name="SecureDelete")
