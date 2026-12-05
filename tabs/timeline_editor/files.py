"""Timeline Editor: the project file - new, open, save, and bringing back the
timeline the last session didn't save."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox

from core import timeline as tl
from core.i18n import t, t_or
from tabs.kit import dialogs
from tabs.timeline_editor.session import Session
from tabs.timeline_editor.shared import SIZES, autosave_path, remove


class ProjectFiles:
    """*picture* is the page's (size, fps) settings; *add_to_bin(path)* puts a
    project's media in the bin; *say* writes to the log."""

    def __init__(
        self,
        page: tk.Misc,
        session: Session,
        *,
        picture: tuple[tk.StringVar, tk.StringVar],
        media: Callable[[], list[str]],
        add_to_bin: Callable[[str], object],
        say: Callable[[str], object],
    ) -> None:
        self._page = page
        self._session = session
        self._size, self._fps = picture
        self._media = media
        self._add_to_bin = add_to_bin
        self._say = say
        self.restore_bar: tk.Frame | None = None

    def _show_picture(self, project: tl.Project) -> None:
        self._size.set(f"{project.width}x{project.height}")
        self._fps.set(f"{project.fps:g}")

    def restore(self) -> None:
        """Bring back the timeline the last session didn't save."""
        try:
            project = tl.Project.load(autosave_path())
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror(t("common.error"), str(exc), parent=self._page)
            return
        self._session.snapshot()
        self._session.replace(project.to_json())
        self._show_picture(project)
        for c in (c for tr in project.tracks for c in tr.clips if c.path):
            if c.path not in self._media():
                self._add_to_bin(c.path)
        if self.restore_bar is not None:
            self.restore_bar.pack_forget()
        self._session.show_name()

    def discard_autosave(self) -> None:
        remove(autosave_path())
        if self.restore_bar is not None:
            self.restore_bar.pack_forget()

    def _may_replace(self) -> bool:
        """True when the project can be replaced: saved, or the person says so."""
        return not self._session.unsaved or messagebox.askyesno(
            t_or("timeline.new", "🆕 New"),
            t_or("timeline.start_again", "Start a new timeline? Unsaved changes are lost."),
            parent=self._page,
        )

    def new_project(self) -> None:
        if not self._may_replace():
            return
        s = self._session
        discarded = s.unsaved  # this session's work, let go on purpose
        s.snapshot()
        w, h = SIZES.get(self._size.get(), (1920, 1080))
        s.replace(tl.Project.new(w, h, float(self._fps.get() or 30)).to_json())
        s.path = ""
        s.saved = s.project.to_json()
        if discarded:  # (the last session's safe copy stays until restored or discarded)
            remove(autosave_path())
        s.show_name()

    def save_project(self) -> None:
        s = self._session
        path = dialogs.asksaveasfilename(
            defaultextension=".ffwtl",
            filetypes=[(t_or("timeline.projects", "Timeline projects"), "*.ffwtl")],
            initialfile=os.path.basename(s.path) or "timeline.ffwtl",
        )
        if path:
            s.project.save(path)
            s.path = path
            s.saved_now()
            self._say(t_or("timeline.saved", "Saved {path}").format(path=path))

    def open_project(self, path: str = "") -> None:
        path = path or dialogs.askopenfilename(
            filetypes=[(t_or("timeline.projects", "Timeline projects"), "*.ffwtl")]
        )
        if not path or not self._may_replace():
            return
        try:
            project = tl.Project.load(path)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror(t("common.error"), str(exc), parent=self._page)
            return
        s = self._session
        s.snapshot()
        s.replace(project.to_json())
        s.path = path
        s.saved_now()
        self._show_picture(project)
        missing = project.missing()
        if missing:
            messagebox.showwarning(
                t("common.warning"),
                t_or("timeline.missing", "These files are missing:\n{files}").format(
                    files="\n".join(missing)
                ),
                parent=self._page,
            )
