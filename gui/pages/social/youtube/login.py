"""gui/pages/social/youtube/login.py - the Video Downloader's "Sign-in & bot
checks" page: YouTube's PO tokens (core/bgutil.py) on or off, and the person's
own login, from their browser or a cookies.txt file.

What is set here is saved and used by every yt-dlp run in the app
(core/ytdlp.base_argv): fetching info, downloads, subtitles, the batch queue
and the command line.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import bgutil, browsers, settings, tasks
from core.i18n import t_or
from gui.kit import dialogs
from gui.kit.var import BooleanVar, StringVar

#: the first line of a cookies.txt (Netscape format), as browsers' exporters write it
_COOKIE_HEADERS = ("# netscape http cookie file", "# http cookie file")


def is_cookies_file(path: str) -> bool:
    """*path* looks like a cookies.txt: the Netscape header, or lines of seven
    tab-separated fields."""
    if not path.lower().endswith(".txt") or not os.path.isfile(path):
        return False
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            head = [fh.readline() for _ in range(20)]
    except OSError:
        return False
    if head and head[0].strip().lower().startswith(_COOKIE_HEADERS):
        return True
    rows = [line for line in head if line.strip() and not line.startswith("#")]
    return bool(rows) and all(len(line.rstrip("\n").split("\t")) == 7 for line in rows)


class LoginPanel(QObject):
    """PO tokens, and the person's own YouTube login (optional)."""

    page_part = True
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._found: list[browsers.Browser] = []
        self._args: dict[str, str] = {}  # shown name -> --cookies-from-browser value
        self._none = t_or("youtube.login.none", "Don't use")
        self._found_text = ""
        self._po_var = BooleanVar(settings.YTDLP_PO_TOKENS.get())
        self._cookies_var = StringVar(settings.YTDLP_COOKIES_FILE.get())
        self._browser_var = StringVar(self._none)
        self._po_var.trace_add("write", lambda *_: self._po_changed())
        self._cookies_var.trace_add("write", lambda *_: self._cookies_changed())
        self._browser_var.trace_add("write", lambda *_: self._browser_chosen())
        self._show_browsers([])
        self.find_browsers(announce=False)

    # ── what the QML shows ───────────────────────────────────────────
    def _g_vars(self) -> dict[str, QObject]:
        return {"po": self._po_var, "cookies": self._cookies_var, "browser": self._browser_var}

    def _g_browsers(self) -> list[str]:
        return [self._none, *self._args]

    def _g_found(self) -> str:
        return self._found_text

    def _g_bgutil(self) -> str:
        install = bgutil.locate()
        if install is not None:
            return f"bgutil {install.version}"
        return t_or("youtube.login.no_bgutil", "bgutil isn't in this copy")

    lvars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    browserChoices = Property("QVariantList", _g_browsers, notify=changed)  # type: ignore[assignment]
    foundText = Property(str, _g_found, notify=changed)  # type: ignore[assignment]
    bgutilState = Property(str, _g_bgutil, constant=True)  # type: ignore[assignment]

    # ── what the person does ─────────────────────────────────────────
    def _po_changed(self) -> None:
        settings.YTDLP_PO_TOKENS.set(bool(self._po_var.get()))

    def _cookies_changed(self) -> None:
        settings.YTDLP_COOKIES_FILE.set(self._cookies_var.get().strip())

    @Slot()
    def browse(self) -> None:
        path = dialogs.ask_open("text")
        if path:
            self.use_cookies_file(path)

    def use_cookies_file(self, path: str) -> bool:
        """Use *path* as the login (a dropped or chosen cookies.txt); False
        when it isn't one."""
        if not is_cookies_file(path):
            return False
        self._cookies_var.set(path)
        self._browser_var.set(self._none)
        settings.YTDLP_COOKIES_BROWSER.set("")
        return True

    def _browser_chosen(self) -> None:
        settings.YTDLP_COOKIES_BROWSER.set(self._args.get(self._browser_var.get(), ""))

    @Slot()
    def findBrowsers(self) -> None:
        self.find_browsers()

    def find_browsers(self, announce: bool = True) -> None:
        """Look for browsers (in the background: their folders can be large)."""
        if announce:
            self._found_text = t_or("youtube.login.looking", "Looking…")
            self.changed.emit()
        tasks.submit(
            browsers.find,
            on_done=lambda found: self._show_browsers(found, announce),
            name="find browsers",
        )

    def _show_browsers(self, found: list[browsers.Browser], announce: bool = False) -> None:
        self._found = found
        locked = t_or("youtube.login.locked", "{name} (may be locked)")
        args = {(locked.format(name=b.name) if b.locked else b.name): b.arg for b in found}
        saved = settings.YTDLP_COOKIES_BROWSER.get()
        if saved and saved not in args.values():  # saved, but not found now
            args[browsers.name_of(saved, found)] = saved
        self._args = args
        if announce:
            self._found_text = self._found_line(found)
        self.changed.emit()
        chosen = [name for name, arg in args.items() if arg == saved]
        self._browser_var.set(chosen[0] if chosen else self._none)

    @staticmethod
    def _found_line(found: list[browsers.Browser]) -> str:
        if not found:
            return t_or("youtube.login.none_found", "No browser logins were found.")
        names = ", ".join(dict.fromkeys(b.name for b in found))
        return t_or("youtube.login.found", "Found: {names}").format(names=names)
