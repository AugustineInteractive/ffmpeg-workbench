"""
core/browsers.py - the web browsers on this computer whose YouTube login
yt-dlp can use (``--cookies-from-browser``).

Only looks for the browsers' own cookie databases; nothing is read here.
yt-dlp reads the cookies itself when a download starts, so a login stays
current (a cookies.txt file goes stale as YouTube renews its cookies).

Each browser is passed with the folder it keeps its profiles in, so Firefox's
relatives (LibreWolf, Zen, Floorp, Waterfox) and the Snap and Flatpak
packages work too: yt-dlp uses the most recently used profile in it.

On Windows, Chrome and the browsers built on it encrypt their cookies so that
only the browser itself can read them ("app-bound encryption") and lock the
file while open: yt-dlp often can't use them there, so they are marked.
Firefox and its relatives work everywhere.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import NamedTuple


@dataclass(frozen=True, slots=True)
class Browser:
    name: str  # shown, e.g. "Firefox (Flatpak)"
    arg: str  # yt-dlp's --cookies-from-browser value, e.g. "firefox:/home/me/.mozilla/firefox"
    locked: bool = False  # Windows Chrome family: often unreadable by other programs


class _FirefoxBrowser(NamedTuple):
    """One row of _FIREFOX: the browser's name, its profile folders (relative to the home folder), its Windows folder."""

    name: str
    homes: tuple[str, ...]
    windows: str


#: Firefox and relatives: (name, Linux folders under HOME, Windows folder under APPDATA)
_FIREFOX: tuple[_FirefoxBrowser, ...] = (
    _FirefoxBrowser(
        "Firefox",
        (
            ".mozilla/firefox",
            ".config/mozilla/firefox",
            "snap/firefox/common/.mozilla/firefox",
            ".var/app/org.mozilla.firefox/.mozilla/firefox",
            ".var/app/org.mozilla.firefox/config/mozilla/firefox",
        ),
        "Mozilla/Firefox",
    ),
    _FirefoxBrowser(
        "LibreWolf",
        (
            ".librewolf",
            ".config/librewolf/librewolf",
            ".var/app/io.gitlab.librewolf-community/.librewolf",
        ),
        "librewolf",
    ),
    _FirefoxBrowser("Zen", (".zen", ".config/zen", ".var/app/app.zen_browser.zen/.zen"), "zen"),
    _FirefoxBrowser("Floorp", (".floorp", ".var/app/one.ablaze.floorp/.floorp"), "Floorp"),
    _FirefoxBrowser(
        "Waterfox", (".waterfox", ".var/app/net.waterfox.waterfox/.waterfox"), "Waterfox"
    ),
)


class _ChromiumBrowser(NamedTuple):
    """One row of _CHROMIUM: yt-dlp's name for it, its name, profile folders (from home), Windows and macOS folders."""

    key: str
    name: str
    homes: tuple[str, ...]
    windows: str
    mac: str


#: Chrome family: (yt-dlp name, shown name, Linux folders under HOME, Windows folder, Windows base)
_CHROMIUM: tuple[_ChromiumBrowser, ...] = (
    _ChromiumBrowser(
        "chrome",
        "Chrome",
        (".config/google-chrome", ".var/app/com.google.Chrome/config/google-chrome"),
        "Google/Chrome/User Data",
        "LOCALAPPDATA",
    ),
    _ChromiumBrowser(
        "chromium",
        "Chromium",
        (
            ".config/chromium",
            "snap/chromium/common/chromium",
            ".var/app/org.chromium.Chromium/config/chromium",
        ),
        "Chromium/User Data",
        "LOCALAPPDATA",
    ),
    _ChromiumBrowser(
        "brave",
        "Brave",
        (
            ".config/BraveSoftware/Brave-Browser",
            ".var/app/com.brave.Browser/config/BraveSoftware/Brave-Browser",
        ),
        "BraveSoftware/Brave-Browser/User Data",
        "LOCALAPPDATA",
    ),
    _ChromiumBrowser(
        "edge",
        "Edge",
        (".config/microsoft-edge", ".var/app/com.microsoft.Edge/config/microsoft-edge"),
        "Microsoft/Edge/User Data",
        "LOCALAPPDATA",
    ),
    _ChromiumBrowser(
        "vivaldi", "Vivaldi", (".config/vivaldi",), "Vivaldi/User Data", "LOCALAPPDATA"
    ),
    _ChromiumBrowser(
        "opera", "Opera", (".config/opera",), "Opera Software/Opera Stable", "APPDATA"
    ),
)


def _has(root: str, filename: str, depth: int = 4) -> bool:
    """*filename* somewhere in *root*, at most *depth* folders down."""
    if not os.path.isdir(root):
        return False
    base = root.rstrip(os.sep).count(os.sep)
    for dirpath, dirs, files in os.walk(root):
        if filename in files:
            return True
        if dirpath.count(os.sep) - base >= depth:
            dirs.clear()
    return False


def _label(name: str, rel: str) -> str:
    if rel.startswith("snap/"):
        return f"{name} (Snap)"
    if rel.startswith(".var/app/"):
        return f"{name} (Flatpak)"
    return name


def _linux(home: str) -> list[Browser]:
    found: list[Browser] = []
    for name, rels, _win in _FIREFOX:
        for rel in rels:
            root = os.path.join(home, *rel.split("/"))
            if _has(root, "cookies.sqlite"):
                found.append(Browser(_label(name, rel), f"firefox:{root}"))
    for key, name, rels, _win, _base in _CHROMIUM:
        for rel in rels:
            root = os.path.join(home, *rel.split("/"))
            if _has(root, "Cookies"):
                found.append(Browser(_label(name, rel), f"{key}:{root}"))
    return found


def _windows(env: Mapping[str, str]) -> list[Browser]:
    found: list[Browser] = []
    appdata = env.get("APPDATA", "")
    for name, _rels, win in _FIREFOX:
        root = os.path.join(appdata, *win.split("/"))
        if appdata and _has(root, "cookies.sqlite"):
            found.append(Browser(name, f"firefox:{root}"))
    for key, name, _rels, win, base in _CHROMIUM:
        folder = env.get(base, "")
        root = os.path.join(folder, *win.split("/"))
        if folder and _has(root, "Cookies"):
            found.append(Browser(name, f"{key}:{root}", locked=True))
    return found


def find(env: Mapping[str, str] | None = None, *, windows: bool | None = None) -> list[Browser]:
    """The browsers with a cookie store here, Firefox and its relatives first."""
    env = os.environ if env is None else env
    windows = os.name == "nt" if windows is None else windows
    if windows:
        return _windows(env)
    home = env.get("HOME") or os.path.expanduser("~")
    return _linux(home)


def name_of(arg: str, found: list[Browser]) -> str:
    """What to call a saved --cookies-from-browser value."""
    for b in found:
        if b.arg == arg:
            return b.name
    return arg.split(":", 1)[0].capitalize() if arg else ""
