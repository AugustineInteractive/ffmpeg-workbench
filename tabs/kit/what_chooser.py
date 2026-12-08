"""
tabs/kit/what_chooser.py - "What to run": a tool or custom tab with its
settings, or a job file - for the Batch Processor and Watch Folder.

A tool's settings can be as it opens, one of its own built-in presets (the
entries of its preset drop-down, read from the tool itself the first time it is
chosen), or one of the person's own presets (★ My presets).  A job file brings
its tool and settings with it.  :meth:`WhatChooser.what` gives the choice as a
tabs.kit.job_runner.What, or a plain reason it can't run.
"""

from __future__ import annotations

import contextlib
import logging
import tempfile
import tkinter as tk
import uuid
from dataclasses import dataclass
from enum import StrEnum
from tkinter import ttk

from core import user_presets as up
from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT, form_row
from tabs.builder import catalog
from tabs.kit.job_runner import What, builtin_presets, runnable_kinds, why_not
from tabs.kit.my_presets import MINE
from tabs.kit.tktyped import on_write
from tabs.widgets import FileRow

logger = logging.getLogger("crossfader.what_chooser")


class Source(StrEnum):
    TOOL = "tool"
    JOB = "job"


class PresetKind(StrEnum):
    AS_OPENS = "as_opens"
    BUILTIN = "builtin"
    MINE = "mine"


@dataclass(frozen=True)
class _Choice:
    kind: PresetKind
    name: str = ""


#: A tool's built-in presets, read once per tool (building a page takes a moment).
_BUILTINS: dict[str, list[str]] = {}


def read_builtins(owner: tk.Misc, kind: str) -> list[str]:
    """*kind*'s own presets, from its page built out of sight (kept for next time)."""
    if kind in _BUILTINS:
        return _BUILTINS[kind]
    from tabs.builder.step_mode import StepHost

    found: list[str] = []
    host = None
    try:
        host = StepHost(owner, kind, tempfile.gettempdir(), uuid.uuid4().hex[:10])
        host.win.update_idletasks()
        found = builtin_presets(host.tab)
    except Exception:  # the tool's own bug: logged, and it simply offers no presets
        logger.exception("what chooser: %s could not be built", kind)
    finally:
        if host is not None:
            host.destroy()
    _BUILTINS[kind] = found
    return found


class WhatChooser:
    """The "What to run" rows, in *parent* (a frame of its own, :attr:`frame`)."""

    def __init__(self, parent: tk.Misc) -> None:
        self.frame = tk.Frame(parent)
        self.source_var = tk.StringVar(self.frame, Source.TOOL.value)
        self.tool_var = tk.StringVar(self.frame)
        self.preset_var = tk.StringVar(self.frame)
        self._kinds: list[str] = []
        self._choices: list[_Choice] = []
        top = tk.Frame(self.frame)
        top.pack(fill="x")
        for value, key in (
            (Source.TOOL, "automation.source_tool"),
            (Source.JOB, "automation.source_job"),
        ):
            tk.Radiobutton(
                top, text=t(key), value=value.value, variable=self.source_var,
                command=self._source_changed,
            ).pack(side="left", padx=px(0, 12))  # fmt: skip
        self.tool_rows = tk.Frame(self.frame)
        self.tool_box = ttk.Combobox(
            self.tool_rows, textvariable=self.tool_var, state="readonly", width=40,
            postcommand=self.refresh_tools,
        )  # fmt: skip
        self.tool_box.bind("<<ComboboxSelected>>", lambda _e: self._tool_changed())
        form_row(self.tool_rows, 0, t("automation.tool"), self.tool_box, label_width=14)
        self.preset_box = ttk.Combobox(
            self.tool_rows, textvariable=self.preset_var, state="readonly", width=40,
            postcommand=self._fill_presets,
        )  # fmt: skip
        form_row(self.tool_rows, 1, t("automation.settings"), self.preset_box, label_width=14)
        self.job_row = FileRow(self.frame, t("automation.job_file"), kind="job")
        self.note = tk.Label(
            self.frame, text="", fg=CLR["fgdim"], font=(UI_FONT, 9), justify="left", anchor="w"
        )
        on_write(self.job_row.var, self._job_changed)
        self.refresh_tools()
        self._source_changed()

    # ── the rows ──────────────────────────────────────────────────────
    def _source(self) -> Source:
        try:
            return Source(self.source_var.get())
        except ValueError:
            return Source.TOOL

    def _source_changed(self) -> None:
        self.tool_rows.pack_forget()
        self.job_row.pack_forget()
        self.note.pack_forget()
        if self._source() is Source.TOOL:
            self.tool_rows.pack(fill="x", pady=px(4, 0))
        else:
            self.job_row.pack(fill="x", pady=px(4, 0))
            self._job_changed()
        self.note.pack(fill="x", pady=px(2, 0))

    def refresh_tools(self) -> None:
        """The tools and custom tabs that can run on files (custom tabs change)."""
        kind = self.kind()
        self._kinds = runnable_kinds()
        self.tool_box.configure(
            values=[f"{catalog.icon(k)}  {catalog.name(k)}" for k in self._kinds]
        )
        if kind in self._kinds:
            self.tool_box.current(self._kinds.index(kind))
        elif self._kinds and not self.tool_var.get():
            self.tool_box.current(0)
            self._tool_changed()

    def kind(self) -> str:
        """The chosen tool's (or custom tab's) id ("" before one is chosen)."""
        i = self.tool_box.current()
        return self._kinds[i] if 0 <= i < len(self._kinds) else ""

    def choose(self, kind: str) -> bool:
        """Choose tool or custom tab *kind* (as the tool, with its settings as it opens)."""
        self.refresh_tools()
        if kind not in self._kinds:
            return False
        self.source_var.set(Source.TOOL.value)
        self._source_changed()
        self.tool_box.current(self._kinds.index(kind))
        self._tool_changed()
        return True

    def _tool_changed(self) -> None:
        self._choices = [_Choice(PresetKind.AS_OPENS)]
        self.preset_box.configure(values=[t("automation.as_it_opens")])
        self.preset_box.current(0)
        self.note.configure(text="")

    def _fill_presets(self) -> None:
        """The preset list, when it opens: the tool's own presets, then the person's."""
        kind = self.kind()
        if not kind:
            return
        chosen = self._chosen()
        choices = [_Choice(PresetKind.AS_OPENS)]
        choices += [_Choice(PresetKind.BUILTIN, n) for n in read_builtins(self.frame, kind)]
        choices += [_Choice(PresetKind.MINE, n) for n in up.names(kind)]
        self._choices = choices
        self.preset_box.configure(values=[self._label(c) for c in choices])
        with contextlib.suppress(ValueError):
            self.preset_box.current(choices.index(chosen))

    @staticmethod
    def _label(c: _Choice) -> str:
        if c.kind is PresetKind.AS_OPENS:
            return t("automation.as_it_opens")
        return MINE + c.name if c.kind is PresetKind.MINE else c.name

    def _chosen(self) -> _Choice:
        i = self.preset_box.current()
        return self._choices[i] if 0 <= i < len(self._choices) else _Choice(PresetKind.AS_OPENS)

    def _job_changed(self) -> None:
        path = self.job_row.path
        if not path:
            self.note.configure(text=t("automation.job_hint"))
            return
        try:
            self.note.configure(text=self._describe(up.read_job(path)))
        except (OSError, ValueError) as exc:
            self.note.configure(text=t("my_presets.not_a_job", why=exc))

    @staticmethod
    def _describe(job: up.Job) -> str:
        problem = why_not(job.tool)
        if problem:
            return problem
        return t("automation.job_runs", tool=catalog.name(job.tool))

    # ── the choice ────────────────────────────────────────────────────
    def what(self) -> What:
        """What to run; ValueError with a plain reason when it can't."""
        if self._source() is Source.JOB:
            path = self.job_row.path
            if not path:
                raise ValueError(t("automation.choose_job"))
            try:
                job = up.read_job(path)
            except (OSError, ValueError) as exc:
                raise ValueError(t("my_presets.not_a_job", why=exc)) from exc
            problem = why_not(job.tool)
            if problem:
                raise ValueError(problem)
            return What.of_job(job)
        kind = self.kind()
        if not kind:
            raise ValueError(t("automation.choose_tool"))
        problem = why_not(kind)
        if problem:
            raise ValueError(problem)
        chosen = self._chosen()
        if chosen.kind is PresetKind.MINE:
            preset = up.find(kind, chosen.name)
            if preset is None:
                raise ValueError(t("automation.no_preset", preset=chosen.name))
            return What(kind, preset.settings)
        if chosen.kind is PresetKind.BUILTIN:
            return What(kind, builtin=chosen.name)
        return What(kind)

    def describe(self) -> str:
        """What is chosen, in a few words (for the log)."""
        try:
            what = self.what()
        except ValueError as exc:
            return str(exc)
        extra = self._label(self._chosen()) if self._source() is Source.TOOL else ""
        return f"{what.name()} ({extra})" if extra else what.name()
