"""Video Downloader: the page itself - made from its parts."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable

from core import proc as _proc
from core.i18n import t_or
from tabs.kit.tktyped import show_tab
from tabs.social.youtube.layout import LayoutPart


class YouTubeDownloaderTab(LayoutPart):
    """The Video Downloader page: every part together, plus what the app asks of a page."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._video_info = {}
        self._format_options = []
        self._auto_audio = False
        self._thumb_photo = None
        self._active_proc = None
        self._batch_running = False
        self._record_proc = None
        self._record_start = 0.0
        self._history = []
        self._history_visible = True
        self._batch_visible = False
        # Last value we auto-suggested into the "Save to" box. Used to detect
        # whether the user has manually changed it: if the box still matches
        # the auto-suggestion, a new fetch is allowed to refresh it; if the
        # user typed/browsed something else, we leave it alone.
        self._last_auto_out = ""
        self._start_after_fetch = False  # a link from the Start page: download once fetched

        self._load_history()
        self._build_ui()
        self.after(200, self._check_ytdlp)

    def on_app_closing(self) -> None:
        """The app is quitting: stop a live-stream recording (the file is kept)."""
        _proc.kill_tree(self._record_proc)

    def load_file(self, path: str) -> bool:
        """A cookies.txt dropped on the page becomes the login; nothing else is taken."""
        if not self._login.use_cookies_file(path):
            return False
        show_tab(self._settings_nb, str(self._tab_login))
        self.log(
            self.console,
            t_or("youtube.login.using", "Using the login in {name}").format(
                name=os.path.basename(path)
            ),
        )
        return True

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py; tabs/kit/contracts.py HasHotkeys)."""
        return {
            "paste_fetch": self.paste_and_fetch,
            "batch": self._toggle_batch,
            "history": self._toggle_history,
        }
