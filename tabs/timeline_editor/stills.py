"""Timeline Editor: saving the frame at the playhead as a picture, at the
project's full size (a thumbnail, a poster, a still to share)."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox

from core import proc as _proc
from core import tasks
from core import timeline as tl
from core.i18n import t
from tabs.kit import dialogs


class FrameSaver:
    """*project()* and *playhead()* say what to save; *folder()* is the
    preview's work folder (for text); *say* writes to the log."""

    def __init__(
        self,
        page: tk.Misc,
        *,
        project: Callable[[], tl.Project],
        playhead: Callable[[], float],
        folder: Callable[[], str],
        say: Callable[[str], object],
    ) -> None:
        self._page = page
        self._project = project
        self._playhead = playhead
        self._folder = folder
        self._say = say
        self.last = ""  # the last picture saved

    def save(self) -> None:
        """Ask where, then save the frame at the playhead (off the UI thread)."""
        project, at = self._project(), self._playhead()
        missing = project.missing()
        if project.duration <= 0 or missing:
            text = t("timeline.nothing_yet") if not missing else "\n".join(missing)
            messagebox.showwarning(t("common.warning"), text, parent=self._page)
            return
        out = dialogs.ask_save(
            f"timeline frame {at:.2f}s.png",
            kind="image",
            defaultextension=".png",
            title=t("timeline.save_frame_title"),
            parent=self._page,
        )
        cmd = tl.still_cmd(project, at, out, self._folder()) if out else None
        if cmd is None:
            return

        def work() -> int:
            return _proc.run(cmd, timeout=120).returncode

        tasks.submit(
            work,
            on_done=lambda rc: self._saved(rc, out),
            on_error=lambda _e: self._saved(1, out),
            name="TimelineStill",
        )

    def _saved(self, rc: int, out: str) -> None:
        if rc == 0 and os.path.isfile(out):
            self.last = out
            self._say(t("timeline.frame_saved", path=out))
            return
        messagebox.showerror(
            t("common.error"), t("timeline.frame_not_saved", path=out), parent=self._page
        )
