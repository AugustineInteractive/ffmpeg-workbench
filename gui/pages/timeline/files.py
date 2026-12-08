"""Timeline Editor: the project file - new, open, save, and bringing back the
timeline the last session didn't save."""

from __future__ import annotations

import os
from collections.abc import Callable

from core import timeline as tl
from core.i18n import t, t_or
from core.timeline_files import EXTENSION, SIZES, autosave_path, remove
from gui.kit import dialogs
from gui.kit.var import StringVar
from gui.pages.timeline.session import Session


class ProjectFiles:
    """*picture* is the page's (size, fps) settings; *add_to_bin(path)* puts a
    project's media in the bin; *say* writes to the log; *offer(bool)* shows or
    hides the "bring back the last timeline?" bar."""

    def __init__(
        self,
        session: Session,
        *,
        picture: tuple[StringVar, StringVar],
        media: Callable[[], list[str]],
        add_to_bin: Callable[[str], object],
        say: Callable[[str], object],
        offer: Callable[[bool], object],
    ) -> None:
        self._session = session
        self._size, self._fps = picture
        self._media = media
        self._add_to_bin = add_to_bin
        self._say = say
        self._offer = offer

    def _show_picture(self, project: tl.Project) -> None:
        self._size.set(f"{project.width}x{project.height}")
        self._fps.set(f"{project.fps:g}")

    def restore(self) -> None:
        """Bring back the timeline the last session didn't save."""
        try:
            project = tl.Project.load(autosave_path())
        except (OSError, ValueError, KeyError, TypeError) as exc:
            dialogs.showerror(t("common.error"), str(exc))
            return
        self._session.snapshot()
        self._session.replace(project.to_json())
        self._show_picture(project)
        for c in (c for tr in project.tracks for c in tr.clips if c.path):
            if c.path not in self._media():
                self._add_to_bin(c.path)
        self._offer(False)
        self._session.show_name()

    def discard_autosave(self) -> None:
        remove(autosave_path())
        self._offer(False)

    def _may_replace(self) -> bool:
        """True when the project can be replaced: saved, or the person says so."""
        return not self._session.unsaved or dialogs.askyesno(
            t_or("timeline.new", "🆕 New"),
            t_or("timeline.start_again", "Start a new timeline? Unsaved changes are lost."),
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
        path = dialogs.ask_save(
            s.path or "timeline" + EXTENSION, kind="timeline", defaultextension=EXTENSION
        )
        if path:
            s.project.save(path)
            s.path = path
            s.saved_now()
            self._say(t_or("timeline.saved", "Saved {path}").format(path=path))

    def open_project(self, path: str = "") -> None:
        path = path or dialogs.ask_open("timeline")
        if not path or not self._may_replace():
            return
        try:
            project = tl.Project.load(path)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            dialogs.showerror(t("common.error"), str(exc))
            return
        s = self._session
        s.snapshot()
        s.replace(project.to_json())
        s.path = path
        s.saved_now()
        self._show_picture(project)
        for c in (c for tr in project.tracks for c in tr.clips if c.path):
            if c.path not in self._media() and os.path.isfile(c.path):
                self._add_to_bin(c.path)
        missing = project.missing()
        if missing:
            dialogs.showwarning(
                t("common.warning"),
                t_or("timeline.missing", "These files are missing:\n{files}").format(
                    files="\n".join(missing)
                ),
            )
