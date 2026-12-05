"""Timeline Editor: keeping track of edits - the undo snapshots, the unsaved mark and
the autosave that brings work back after a crash."""

from __future__ import annotations

import contextlib
import os

from core.i18n import t_or
from tabs.timeline_editor.playback import PlaybackPart
from tabs.timeline_editor.shared import AUTOSAVE_AFTER_MS, UNDO_STEPS, autosave_path, remove


class HistoryPart(PlaybackPart):
    """Timeline Editor: keeping track of edits - the undo snapshots, the unsaved mark and"""

    def _snapshot(self) -> None:
        """Remember the project as it is (one undo step)."""
        self._undo.append(self.project.to_json())
        del self._undo[:-UNDO_STEPS]
        self._redo.clear()
        self._edited()

    @property
    def unsaved(self) -> bool:
        """Changed since it was last saved (or started) - and not empty."""
        return self.project.duration > 0 and self.project.to_json() != self._saved

    def _edited(self) -> None:
        """After an edit: keep the project safe soon, and say it isn't saved."""
        if self._autosave_job is not None:
            self.after_cancel(self._autosave_job)
        self._autosave_job = self.after(AUTOSAVE_AFTER_MS, self.autosave)
        self.after_idle(self._show_name)

    def _show_name(self) -> None:
        if not self.winfo_exists():
            return
        name = os.path.basename(self.path) or t_or("timeline.untitled", "Untitled timeline")
        mark = t_or("timeline.unsaved_mark", "  • not saved") if self.unsaved else ""
        self.name_lbl.config(text=name + mark)

    def _saved_now(self) -> None:
        self._saved = self.project.to_json()
        remove(autosave_path())
        self._show_name()

    def autosave(self) -> None:
        """Keep an unsaved project where :meth:`restore` finds it after a crash."""
        self._autosave_job = None
        if not self.winfo_exists():
            return
        if self.unsaved:
            with contextlib.suppress(OSError):
                self.project.save(autosave_path())
        else:
            remove(autosave_path())
        self._show_name()
