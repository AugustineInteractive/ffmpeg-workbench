"""Settings: the Privacy section - whether the app keeps a log, whether custom tabs
may run the person's own Python code, and deleting files so they can't simply be
read back (the logs, unless other files or a folder are chosen; core/shred.py)."""

from __future__ import annotations

import os

from PySide6.QtCore import Property, Signal, Slot

from core import logs, settings, tasks
from core.i18n import t
from core.paths import log_dir
from core.shred import Result, files_in, shred
from gui.kit import dialogs
from gui.kit.var import BooleanVar
from gui.pages.system.settings.part import Part


class PrivacyPart(Part):
    """The two switches and secure delete."""

    targetsChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.keep_var = BooleanVar(settings.KEEP_LOGS.get())
        self.python_var = BooleanVar(settings.CUSTOM_PYTHON.get())
        self.keep_var.trace_add("write", lambda *_: self._keep_changed())
        self.python_var.trace_add("write", lambda *_: self._python_changed())
        self.targets: list[str] = []  # empty: the logs
        self._busy = False

    # ── the switches ──────────────────────────────────────────────────────────
    def _keep_changed(self) -> None:
        on = bool(self.keep_var.get())
        settings.KEEP_LOGS.set(on)
        logs.set_keeping(on)
        self.say(t("privacy.logs_on") if on else t("privacy.logs_off"))

    def _python_changed(self) -> None:
        on = bool(self.python_var.get())
        if on == settings.CUSTOM_PYTHON.get():
            return
        if on and not dialogs.askyesno(t("privacy.allow_python"), t("privacy.allow_python_ask")):
            self.python_var.set(False)
            return
        settings.CUSTOM_PYTHON.set(on)
        self.say(t("privacy.python_saved"))

    # ── secure delete ─────────────────────────────────────────────────────────
    @Slot()
    def chooseFiles(self) -> None:
        picked = dialogs.ask_open_many("any", title=t("privacy.choose_files"))
        if picked:
            self.targets = list(picked)
            self.targetsChanged.emit()

    @Slot()
    def chooseFolder(self) -> None:
        picked = dialogs.ask_directory(title=t("privacy.choose_folder"))
        if picked:
            self.targets = [picked]
            self.targetsChanged.emit()

    @Slot()
    def useLogs(self) -> None:
        self.targets = []
        self.targetsChanged.emit()

    def chosen(self) -> list[str]:
        """What will be deleted: the chosen files or folder, else every log file."""
        return self.targets or logs.log_files()

    def _g_target(self) -> str:
        files = files_in(self.chosen())
        if not self.targets:
            return t("privacy.target_logs", n=len(files), folder=log_dir())
        if len(self.targets) == 1:
            return t("privacy.target_one", path=self.targets[0], n=len(files))
        return t("privacy.target_many", n=len(files))

    def _g_busy(self) -> bool:
        return self._busy

    target = Property(str, _g_target, notify=targetsChanged)  # type: ignore[assignment]
    busy = Property(bool, _g_busy, notify=targetsChanged)  # type: ignore[assignment]

    @Slot()
    def shredNow(self) -> None:
        paths = self.chosen()
        files = files_in(paths)
        if not files:
            self.say(t("privacy.nothing_to_shred"))
            return
        if not dialogs.askyesno(t("privacy.shred_title"), t("privacy.shred_ask", n=len(files))):
            return
        logs_too = not self.targets or any(
            os.path.abspath(p).startswith(os.path.abspath(log_dir())) for p in files
        )
        if logs_too:
            logs.set_keeping(False)  # the open log file is let go first
        self._busy = True
        self.targetsChanged.emit()
        tasks.submit(
            lambda: shred(paths),
            on_done=lambda result: self._shredded(result, logs_too),
            name="SecureDelete",
        )

    def _shredded(self, result: Result, logs_too: bool) -> None:
        if logs_too and settings.KEEP_LOGS.get():
            logs.set_keeping(True)
        self._busy = False
        text = t("privacy.shredded", n=result.files)
        if result.failed:
            text += "\n" + t(
                "privacy.shred_failed",
                n=len(result.failed),
                first=f"{result.failed[0][0]}: {result.failed[0][1]}",
            )
        self.say(text, "bad" if result.failed else "ok")
        self.targetsChanged.emit()
