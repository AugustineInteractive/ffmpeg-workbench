"""Timeline Editor: the project being edited - its undo and redo steps, whether
it's saved, and the autosave that brings work back after a crash."""

from __future__ import annotations

import contextlib
import os
from collections.abc import Callable

from core import timeline as tl
from core import ui
from core.i18n import t_or
from core.timeline_files import AUTOSAVE_AFTER_MS, UNDO_STEPS, autosave_path, remove


class Session:
    """*restored(project)* after undo, redo or a project replaced; *named(text)*
    with the project's name as shown (with the not-saved mark) whenever it may
    have changed."""

    def __init__(
        self, restored: Callable[[tl.Project], object], named: Callable[[str], object]
    ) -> None:
        self._restored = restored
        self._named = named
        self.project = tl.Project.new()
        self.path = ""  # where the project was last saved
        self.undo_steps: list[str] = []
        self.redo_steps: list[str] = []
        self.saved = self.project.to_json()  # the project as last saved (or new)
        self._autosave_job: str | None = None

    def snapshot(self) -> None:
        """Remember the project as it is (one undo step)."""
        self.undo_steps.append(self.project.to_json())
        del self.undo_steps[:-UNDO_STEPS]
        self.redo_steps.clear()
        self.edited()

    @property
    def unsaved(self) -> bool:
        """Changed since it was last saved (or started) - and not empty."""
        return self.project.duration > 0 and self.project.to_json() != self.saved

    def edited(self) -> None:
        """After an edit: keep the project safe soon, and say it isn't saved."""
        if self._autosave_job is not None:
            ui.after_cancel(self._autosave_job)
        self._autosave_job = ui.after(AUTOSAVE_AFTER_MS, self.autosave)
        ui.call_soon(self.show_name)

    def show_name(self) -> None:
        name = os.path.basename(self.path) or t_or("timeline.untitled", "Untitled timeline")
        mark = t_or("timeline.unsaved_mark", "  • not saved") if self.unsaved else ""
        self._named(name + mark)

    def saved_now(self) -> None:
        self.saved = self.project.to_json()
        remove(autosave_path())
        self.show_name()

    def autosave(self) -> None:
        """Keep an unsaved project where :meth:`ProjectFiles.restore` finds it after a crash."""
        self._autosave_job = None
        if self.unsaved:
            with contextlib.suppress(OSError):
                self.project.save(autosave_path())
        else:
            remove(autosave_path())
        self.show_name()

    def keep_safe(self) -> None:
        """The window is closing: an unsaved project is kept safe now, not in a moment."""
        if self.unsaved:
            with contextlib.suppress(OSError):
                self.project.save(autosave_path())

    def replace(self, state: str) -> None:
        """The project becomes *state* (a saved project's JSON)."""
        self.project = tl.Project.from_json(state)
        self._restored(self.project)

    def undo(self) -> None:
        if self.undo_steps:
            self.redo_steps.append(self.project.to_json())
            self.replace(self.undo_steps.pop())
            self.edited()

    def redo(self) -> None:
        if self.redo_steps:
            self.undo_steps.append(self.project.to_json())
            self.replace(self.redo_steps.pop())
            self.edited()
