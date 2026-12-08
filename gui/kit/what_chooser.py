"""gui/kit/what_chooser.py - "What to run": a tool with its settings, or a job file -
for the Batch Processor and Watch Folder (Tk's tabs/kit/what_chooser.py).

A tool's settings can be as it opens, one of its own built-in presets (read from
the tool itself the first time the list opens), or one of the person's own
presets (★).  A job file brings its tool and settings with it.  :meth:`what`
gives the choice as a :class:`~gui.kit.job_runner.What`, or a plain reason it
can't run.  QML: ``WhatChooser { chooser: page.parts.chooser }``
(gui/pages/transcoder/WhatChooser.qml).

The settings keep 1.4's names: ``source_var`` ("tool" / "job"), ``tool_var``
(the tool as listed, "✂  Quick Trimmer"), ``preset_var`` and ``job_row``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import user_presets as up
from core.i18n import t
from gui.kit import job_runner as jr
from gui.kit.page import FileBox
from gui.kit.var import StringVar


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

    def label(self) -> str:
        if self.kind is PresetKind.AS_OPENS:
            return t("automation.as_it_opens")
        return jr.MINE + self.name if self.kind is PresetKind.MINE else self.name


class WhatChooser(QObject):
    page_part = True
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._kinds: list[str] = []
        self._choices: list[_Choice] = [_Choice(PresetKind.AS_OPENS)]
        self.source_var = StringVar(Source.TOOL.value)
        self.tool_var = StringVar()
        self.preset_var = StringVar(t("automation.as_it_opens"))
        self.job_row = FileBox(kind="job", describe=False)
        self._note = ""
        self.refresh_tools()
        self.tool_var.trace_add("write", lambda *_: self._tool_changed())
        self.source_var.trace_add("write", lambda *_: self._note_again())
        self.job_row.var.trace_add("write", lambda *_: self._note_again())
        self._note_again()

    # ── QML ────────────────────────────────────────────────────────────────
    def _g_tools(self) -> list[str]:
        return [jr.label(k) for k in self._kinds]

    def _g_presets(self) -> list[str]:
        return [c.label() for c in self._choices]

    def _g_note(self) -> str:
        return self._note

    def _g_source(self) -> QObject:
        return self.source_var

    def _g_tool(self) -> QObject:
        return self.tool_var

    def _g_preset(self) -> QObject:
        return self.preset_var

    def _g_job(self) -> QObject:
        return self.job_row

    toolChoices = Property("QVariantList", _g_tools, notify=changed)  # type: ignore[assignment]
    presetChoices = Property("QVariantList", _g_presets, notify=changed)  # type: ignore[assignment]
    note = Property(str, _g_note, notify=changed)  # type: ignore[assignment]
    sourceVar = Property(QObject, _g_source, constant=True)  # type: ignore[assignment]
    toolVar = Property(QObject, _g_tool, constant=True)  # type: ignore[assignment]
    presetVar = Property(QObject, _g_preset, constant=True)  # type: ignore[assignment]
    jobRow = Property(QObject, _g_job, constant=True)  # type: ignore[assignment]

    # ── the rows ────────────────────────────────────────────────────────────
    def _source(self) -> Source:
        try:
            return Source(self.source_var.get())
        except ValueError:
            return Source.TOOL

    def refresh_tools(self) -> None:
        """The tools that can run on files."""
        self._kinds = jr.runnable_kinds()
        if self._kinds and self.tool_var.get() not in self._g_tools():
            self.tool_var.set(jr.label(self._kinds[0]))
        self.changed.emit()

    def kind(self) -> str:
        """The chosen tool's id ("" before one is chosen)."""
        labels = self._g_tools()
        text = self.tool_var.get()
        return self._kinds[labels.index(text)] if text in labels else ""

    def choose(self, kind: str) -> bool:
        """Choose tool *kind* (as the tool, with its settings as it opens)."""
        self.refresh_tools()
        if kind not in self._kinds:
            return False
        self.source_var.set(Source.TOOL.value)
        self.tool_var.set(jr.label(kind))
        self._tool_changed()
        return True

    def _tool_changed(self) -> None:
        self._choices = [_Choice(PresetKind.AS_OPENS)]
        self.preset_var.set(self._choices[0].label())
        self._note_again()

    @Slot()
    def fill_presets(self) -> None:
        """The preset list, when it opens: the tool's own presets, then the person's."""
        kind = self.kind()
        if not kind:
            return
        chosen = self.preset_var.get()
        choices = [_Choice(PresetKind.AS_OPENS)]
        choices += [_Choice(PresetKind.BUILTIN, n) for n in jr.read_builtins(kind)]
        choices += [_Choice(PresetKind.MINE, n) for n in up.names(kind)]
        self._choices = choices
        self.changed.emit()
        if chosen not in self._g_presets():
            self.preset_var.set(choices[0].label())

    def _chosen(self) -> _Choice:
        return next(
            (c for c in self._choices if c.label() == self.preset_var.get()),
            _Choice(PresetKind.AS_OPENS),
        )

    def _note_again(self) -> None:
        if self._source() is Source.TOOL:
            self._note = jr.why_not(self.kind()) if self.kind() else ""
        else:
            self._note = self._job_note()
        self.changed.emit()

    def _job_note(self) -> str:
        path = self.job_row.path
        if not path:
            return t("automation.job_hint")
        try:
            job = up.read_job(path)
        except (OSError, ValueError) as exc:
            return t("my_presets.not_a_job", why=exc)
        return jr.why_not(job.tool) or t("automation.job_runs", tool=jr.name(job.tool))

    # ── the choice ──────────────────────────────────────────────────────────
    def what(self) -> jr.What:
        """What to run; ValueError with a plain reason when it can't."""
        if self._source() is Source.JOB:
            path = self.job_row.path
            if not path:
                raise ValueError(t("automation.choose_job"))
            try:
                job = up.read_job(path)
            except (OSError, ValueError) as exc:
                raise ValueError(t("my_presets.not_a_job", why=exc)) from exc
            problem = jr.why_not(job.tool)
            if problem:
                raise ValueError(problem)
            return jr.What.of_job(job)
        kind = self.kind()
        if not kind:
            raise ValueError(t("automation.choose_tool"))
        problem = jr.why_not(kind)
        if problem:
            raise ValueError(problem)
        chosen = self._chosen()
        if chosen.kind is PresetKind.MINE:
            preset = up.find(kind, chosen.name)
            if preset is None:
                raise ValueError(t("automation.no_preset", preset=chosen.name))
            return jr.What(kind, preset.settings)
        if chosen.kind is PresetKind.BUILTIN:
            return jr.What(kind, builtin=chosen.name)
        return jr.What(kind)

    def describe(self) -> str:
        """What is chosen, in a few words (for the log)."""
        try:
            what = self.what()
        except ValueError as exc:
            return str(exc)
        extra = self._chosen().label() if self._source() is Source.TOOL else ""
        return f"{what.name()} ({extra})" if extra else what.name()
