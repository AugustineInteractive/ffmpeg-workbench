"""Timeline Editor: the project file - new, open, save, undo and redo, and restoring
autosaved work."""

from __future__ import annotations

import contextlib
import os
import tkinter as tk
from tkinter import messagebox

from core import timeline as tl
from core.i18n import t, t_or
from tabs.kit import dialogs
from tabs.timeline_editor.editing import EditingPart
from tabs.timeline_editor.shared import SIZES, autosave_path, remove


class FilesPart(EditingPart):
    """Timeline Editor: the project file - new, open, save, undo and redo, and restoring"""

    def _closing(self, event: tk.Event[tk.Misc]) -> None:
        """The window is closing: keep an unsaved project safe now, not in a moment."""
        if event.widget is self and self.unsaved:
            with contextlib.suppress(OSError):
                self.project.save(autosave_path())

    def restore(self) -> None:
        """Bring back the timeline the last session didn't save."""
        try:
            project = tl.Project.load(autosave_path())
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror(t("common.error"), str(exc), parent=self)
            return
        self._snapshot()
        self._restore(project.to_json())
        self.size_var.set(f"{project.width}x{project.height}")
        self.fps_var.set(f"{project.fps:g}")
        for c in (c for tr in project.tracks for c in tr.clips if c.path):
            if c.path not in self.media:
                self.add_to_bin(c.path)
        self.restore_bar.pack_forget()
        self._show_name()

    def discard_autosave(self) -> None:
        remove(autosave_path())
        self.restore_bar.pack_forget()

    def _may_replace(self) -> bool:
        """True when the project can be replaced: saved, or the person says so."""
        return not self.unsaved or messagebox.askyesno(
            t_or("timeline.new", "🆕 New"),
            t_or("timeline.start_again", "Start a new timeline? Unsaved changes are lost."),
            parent=self,
        )

    def _restore(self, state: str) -> None:
        self.project = tl.Project.from_json(state)
        self.canvas.project = self.project
        self.canvas.selected = None
        self.refresh()

    def undo(self) -> None:
        if self._undo:
            self._redo.append(self.project.to_json())
            self._restore(self._undo.pop())
            self._edited()

    def redo(self) -> None:
        if self._redo:
            self._undo.append(self.project.to_json())
            self._restore(self._redo.pop())
            self._edited()

    def new_project(self) -> None:
        if not self._may_replace():
            return
        discarded = self.unsaved  # this session's work, let go on purpose
        self._snapshot()
        w, h = SIZES.get(self.size_var.get(), (1920, 1080))
        self._restore(tl.Project.new(w, h, float(self.fps_var.get() or 30)).to_json())
        self.path = ""
        self._saved = self.project.to_json()
        if discarded:  # (the last session's safe copy stays until restored or discarded)
            remove(autosave_path())
        self._show_name()

    def save_project(self) -> None:
        path = dialogs.asksaveasfilename(
            defaultextension=".ffwtl",
            filetypes=[(t_or("timeline.projects", "Timeline projects"), "*.ffwtl")],
            initialfile=os.path.basename(self.path) or "timeline.ffwtl",
        )
        if path:
            self.project.save(path)
            self.path = path
            self._saved_now()
            self.log(self.console, t_or("timeline.saved", "Saved {path}").format(path=path))

    def open_project(self, path: str = "") -> None:
        path = path or dialogs.askopenfilename(
            filetypes=[(t_or("timeline.projects", "Timeline projects"), "*.ffwtl")]
        )
        if not path or not self._may_replace():
            return
        try:
            project = tl.Project.load(path)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror(t("common.error"), str(exc), parent=self)
            return
        self._snapshot()
        self._restore(project.to_json())
        self.path = path
        self._saved_now()
        self.size_var.set(f"{project.width}x{project.height}")
        self.fps_var.set(f"{project.fps:g}")
        missing = project.missing()
        if missing:
            messagebox.showwarning(
                t("common.warning"),
                t_or("timeline.missing", "These files are missing:\n{files}").format(
                    files="\n".join(missing)
                ),
                parent=self,
            )
