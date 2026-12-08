"""Settings: the System info section (what this computer is, for a bug report)
and the Developer section (a command line into the app's own tools)."""

from __future__ import annotations

import logging
import os
import shlex

from PySide6 import __version__ as pyside_version
from PySide6.QtCore import Property, Signal, Slot, qVersion

from core import ffmpeg as ff
from core import proc, sysinfo, tasks
from core.i18n import t
from gui.kit.page import Log
from gui.kit.var import StringVar
from gui.pages.system.settings.part import Part

logger = logging.getLogger("crossfader.gui")


def _toolkit() -> str:
    return f"Qt {qVersion()} (PySide6 {pyside_version})"


class SystemPart(Part):
    """The computer's details (read in the background the first time they're shown)."""

    infoChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._info = t("advanced_settings.checking")
        self._asked = False

    def on_show(self) -> None:
        if not self._asked:
            self.refresh()

    @Slot()
    def refresh(self) -> None:
        self._asked = True
        tasks.submit(lambda: sysinfo.report(_toolkit()), on_done=self._got, name="SystemInfo")

    def _got(self, text: str) -> None:
        self._info = text
        self.infoChanged.emit()

    def _g_info(self) -> str:
        return self._info

    info = Property(str, _g_info, notify=infoChanged)  # type: ignore[assignment]


def split_command(text: str) -> list[str]:
    """A typed command line as arguments.  On Windows backslashes are path
    separators, not escapes (POSIX rules would turn C:\\x\\ffmpeg.exe into C:xffmpeg.exe)."""
    windows = os.name == "nt"
    try:
        parts = shlex.split(text, posix=not windows)
    except ValueError:
        return text.split()
    if windows:
        parts = [p[1:-1] if len(p) > 1 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts]
    return parts


class DevPart(Part):
    """A command typed and run, what it prints shown below (``dev_console``)."""

    def __init__(self) -> None:
        super().__init__()
        self.dev_cmd_var = StringVar()
        self.dev_console = Log()

    def _g_console(self) -> Log:
        return self.dev_console

    console = Property(Log, _g_console, constant=True)  # type: ignore[assignment]

    @Slot()
    def run(self) -> None:
        cmd_str = self.dev_cmd_var.get().strip()
        if not cmd_str:
            return
        self.dev_console.append(f"$ {cmd_str}")
        tasks.submit(lambda: self._run(split_command(cmd_str)), name="DevCommand")

    def _run(self, parts: list[str]) -> None:
        """On a worker thread: the program, its lines into the console as they come."""
        try:
            child = proc.spawn(parts, stdout=proc.PIPE, stderr=proc.STDOUT, text=True)
        except OSError as exc:
            self.dev_console.append(str(exc), "error")
            return
        for line in proc.lines(child):
            self.dev_console.append(line.rstrip("\n"))
        self.dev_console.append(f"\n[Exited {child.returncode}]")

    @Slot()
    def clear(self) -> None:
        self.dev_console.clear()

    @Slot(str)
    def paste(self, kind: str) -> None:
        """An example command in the box: "version" or "codecs"."""
        self.dev_cmd_var.set(ff.example_cmd(kind))
