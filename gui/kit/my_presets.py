"""gui/kit/my_presets.py - "★ My presets" in every tool's header.

The person's own presets for this tool (choosing one puts its settings back),
"Save current settings as a preset…", "Manage my presets…" (rename, delete,
order), and job files - the settings plus the files, in a file of their own,
opened again later (or run with ``--job``).  What is kept, and where, is
core/user_presets.py; settings are read and set with gui/kit/capture.py, under
1.4's names, so presets and job files from 1.4 still open.

A tool with a preset drop-down of its own also lists the person's presets in it,
marked ★ (:meth:`PresetMenu.join`)."""

from __future__ import annotations

import logging
import os
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import user_presets as up
from core.i18n import t
from gui.kit import capture, dialogs
from gui.kit.var import Var

logger = logging.getLogger("crossfader.my_presets")

#: marks the person's own presets in a tool's drop-down
MINE = "★ "
#: pages that aren't tools (nothing of their own to keep)
NOT_TOOLS = frozenset({"home", "settings", "start"})

_SPEEDS = frozenset(
    [
        "ultrafast",
        "superfast",
        "veryfast",
        "faster",
        "fast",
        "medium",
        "slow",
        "slower",
        "veryslow",
        "placebo",
    ]
)


def is_speed_list(values: list[str]) -> bool:
    """Most of *values* are an encoder's speed presets ("fast", "medium (default)")."""
    words = [v.split()[0].strip("()").lower() for v in values if v.split()]
    return bool(words) and sum(w in _SPEEDS for w in words) * 2 > len(words)


def files_on(page: object) -> list[str]:
    """The existing files *page*'s settings point at (its video and the like)."""
    vals = capture.snapshot(page)["vars"].values()
    return [v for v in vals if isinstance(v, str) and up.looks_like_file(v) and os.path.isfile(v)]


class PresetMenu(QObject):
    """One page's "★ My presets" (``page.parts.my_presets``)."""

    page_part = True
    changed = Signal()
    flashed = Signal(str)  # a word for the button for a moment ("✔ Saved")

    def __init__(self, page: Any, tool: str) -> None:
        super().__init__()
        self._page = page
        self.tool = tool
        self._joined: list[Var[Any]] = []

    def _g_names(self) -> list[str]:
        return up.names(self.tool)

    names = Property("QVariantList", _g_names, notify=changed)  # type: ignore[assignment]

    def _tell(self) -> None:
        self.changed.emit()

    # ── using and keeping presets ────────────────────────────────────────────
    @Slot(str)
    def use(self, name: str) -> None:
        preset = up.find(self.tool, name)
        if preset is not None:
            capture.restore(self._page, preset.settings)
            self.flashed.emit(MINE + preset.name)

    @Slot()
    def save(self) -> None:
        name = up.clean_name(
            dialogs.askstring(t("my_presets.save_title"), t("my_presets.name_prompt")) or ""
        )
        if not name:
            return
        if up.find(self.tool, name) is not None and not dialogs.askyesno(
            t("my_presets.save_title"), t("my_presets.replace_ask", name=name)
        ):
            return
        up.save(self.tool, name, capture.snapshot(self._page))
        self._tell()
        self.flashed.emit("✔ " + t("my_presets.saved"))

    @Slot(int, int)
    def move(self, index: int, step: int) -> None:
        names = up.names(self.tool)
        if 0 <= index < len(names) and 0 <= index + step < len(names):
            names[index], names[index + step] = names[index + step], names[index]
            up.reorder(self.tool, names)
            self._tell()

    @Slot(str)
    def rename(self, old: str) -> None:
        new = dialogs.askstring(
            t("my_presets.rename"), t("my_presets.name_prompt"), initialvalue=old
        )
        if not new or up.clean_name(new) == old:
            return
        try:
            up.rename(self.tool, old, new)
        except ValueError:
            dialogs.showwarning(t("my_presets.rename"), t("my_presets.name_taken"))
            return
        self._tell()

    @Slot(str)
    def delete(self, name: str) -> None:
        if dialogs.askyesno(t("my_presets.delete"), t("my_presets.delete_ask", name=name)):
            up.delete(self.tool, name)
            self._tell()

    # ── job files ────────────────────────────────────────────────────────────
    @Slot(result=str)
    def saveJob(self) -> str:
        path = dialogs.ask_save(
            f"{self.tool}{up.JOB_EXT}",
            kind="job",
            defaultextension=up.JOB_EXT,
            title=t("my_presets.save_job"),
        )
        if not path:
            return ""
        job = up.Job(
            tool=self.tool,
            settings=up.normalise(capture.snapshot(self._page)),
            inputs=files_on(self._page),
        )
        try:
            up.write_job(job, path)
        except OSError as exc:
            dialogs.showerror(t("my_presets.save_job"), str(exc))
            return ""
        return path

    @Slot(result=bool)
    def openJob(self, path: str = "") -> bool:
        """A job file: its tool's page, with the job's settings and files."""
        path = path or dialogs.ask_open("job", title=t("my_presets.open_job"))
        if not path:
            return False
        try:
            job = up.read_job(path)
        except (OSError, ValueError) as exc:
            dialogs.showerror(t("my_presets.open_job"), t("my_presets.not_a_job", why=exc))
            return False
        target: Any = self._page
        if job.tool != self.tool:
            target = self._page.goto_tool(job.tool)
            if target is None:
                dialogs.showerror(
                    t("my_presets.open_job"), t("my_presets.no_such_tool", tool=job.tool)
                )
                return False
        if job.inputs and os.path.isfile(job.inputs[0]):
            try:
                target.load_file(job.inputs[0])
            except Exception:  # the page's bug: the settings still go back
                logger.exception("load_file from a job file")
        capture.restore(target, job.settings)
        return True

    # ── the tool's own preset drop-down ──────────────────────────────────────
    def join(self) -> None:
        """The person's presets join the page's own preset drop-downs (marked ★):
        choosing one puts its settings back."""
        for name, var in capture.variables(self._page).items():
            if "preset" in name.lower() and isinstance(var.get(), str):
                self._joined.append(var)
                var.mine = self  # (Orders.arranged adds the presets to its list)
                var.trace_add("write", lambda *_a, v=var: self._chosen(v))

    def mine_for(self, values: list[str]) -> list[str]:
        """The ★ entries to add to a preset drop-down showing *values*."""
        if is_speed_list(values):
            return []
        return [MINE + n for n in up.names(self.tool)]

    def _chosen(self, var: Var[Any]) -> None:
        text = str(var.get())
        if text.startswith(MINE):
            preset = up.find(self.tool, text[len(MINE) :])
            if preset is not None:
                capture.restore(self._page, preset.settings)


def attach(page: Any, tool: str) -> PresetMenu | None:
    """*page*'s "★ My presets" (None for pages that aren't tools)."""
    if tool in NOT_TOOLS:
        return None
    menu = PresetMenu(page, tool)
    page.my_presets = menu
    menu.join()
    return menu
