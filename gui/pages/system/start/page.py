"""Start: "What do you want to do?" - the page the app opens on (unless Settings
says otherwise).  Three ways in:

* goals - everyday tasks ("Make a file smaller", "Fix the sound"...), each
  showing the few tools that do it, in plain words;
* search - type anything ("vertical", "too big", "hiss") and matching tools
  appear; paste a video link and the Video Downloader opens and starts on it;
* a file - drop one in (or choose it) and get suggestions for that file
  ("It's 1.3 GB - shrink it", "It contains a GPS location - remove it"...);
  opening a suggestion opens the tool with the file already in it.

Plus the tools and files used lately, and Home (every tool)."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any, ClassVar

from PySide6.QtCore import Property, Signal, Slot

from core import catalog, settings, tools
from core import ffmpeg as ff
from core.i18n import t, t_or
from core.ops import youtube as yto
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.page import Page
from gui.kit.var import StringVar
from gui.pages.system.start import cards

if TYPE_CHECKING:
    from core.ffmpeg import MediaInfo

#: what the search box says before anything is typed (1.4 kept it as the box's text)
PLACEHOLDER = "Search, or paste a video link - e.g. too big, vertical, subtitles, slow motion"


class StartPage(Page):
    """The Start page (see the module's docstring)."""

    TOOL = ToolId.START
    accepted_kinds: ClassVar[tuple[str, ...]] = ("media_photos",)

    resultsChanged = Signal()
    fileChanged = Signal()
    recentChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._search_var = StringVar(PLACEHOLDER)
        self._file: tuple[str, MediaInfo] | None = None
        self._error = ""
        self._goal: str | None = None
        self._waiting = False
        self._search_var.trace_add("write", lambda *_: self._typed())

    def on_show(self) -> None:
        """Shown again: the recent lists may have changed."""
        self.recentChanged.emit()

    # ── navigation ──────────────────────────────────────────────────────────
    def _go(self, key: str) -> Any:
        shell = self.shell()
        return shell.show_page(key) if shell is not None else None

    @Slot(str)
    def openTool(self, name: str) -> None:
        self.open_tool(name)

    def open_tool(self, name: str) -> Any:
        """Open tool *name* (its English name, or a custom tab's id); with a file
        chosen, it goes there too."""
        card = cards.tool_card(name)
        if card is None:
            return None
        page = self._go(card["key"])
        if self._file is not None and page is not None and hasattr(page, "load_file"):
            page.load_file(self._file[0])
        return page

    @Slot(str)
    def openKey(self, key: str) -> None:
        """A recent tool (by its key)."""
        self._go(key)

    @Slot()
    def goHome(self) -> None:
        self._go(ToolId.HOME.value)

    # ── search ──────────────────────────────────────────────────────────────
    def query(self) -> str:
        text = self._search_var.get()
        return "" if text == PLACEHOLDER else text.strip()

    def _g_placeholder(self) -> str:
        return PLACEHOLDER

    placeholder = Property(str, _g_placeholder, constant=True)  # type: ignore[assignment]

    def _typed(self) -> None:
        """A moment after typing stops, the results follow."""
        if not self._waiting:
            self._waiting = True
            self.after(120, self._settled)

    def _settled(self) -> None:
        self._waiting = False
        self.resultsChanged.emit()

    @Slot(result=bool)
    def takeLinkIfAny(self) -> bool:
        """A video link in the search box opens the Video Downloader with it
        (which downloads it straight away when it is one video)."""
        link = yto.site_link(self.query())
        if link is None:
            return False
        self.clearSearch()
        page = self._go(ToolId.VIDEO_DOWNLOADER.value)
        take = getattr(page, "take_link", None)
        if callable(take):
            take(link)
        return True

    @Slot()
    def searchEnter(self) -> None:
        if self.takeLinkIfAny():
            return
        found = cards.hits(self.query())
        if found:
            self.open_tool(found[0])

    def search(self, text: str) -> list[str]:
        """Type *text* in the search box (tests); the tools found."""
        self._search_var.set(text)
        self._settled()
        return cards.hits(text) if text.strip() else []

    @Slot()
    def clearSearch(self) -> None:
        self._search_var.set(PLACEHOLDER)  # an empty box shows it again, as 1.4's did
        self._settled()

    # ── goals and results ───────────────────────────────────────────────────
    @Slot(str)
    def showGoal(self, key: str) -> None:
        self._goal = key or None
        self.resultsChanged.emit()

    def results(self) -> dict[str, object]:
        """What's listed: "search" (tools for the words, or nothing and the goals),
        "goal" (a goal's tools), or "goals"."""
        q = self.query()
        if q:
            found = cards.tool_cards(cards.hits(q))
            heading = (
                t_or("start.tools_for", "Tools for “{q}”")
                if found
                else t_or("start.nothing_matches", "Nothing matches “{q}”")
            ).format(q=q)
            return {"mode": "search", "heading": heading, "sub": "", "tools": found}
        g = catalog.goal(self._goal) if self._goal else None
        if g is not None:
            return {
                "mode": "goal",
                "heading": catalog.goal_title(g),
                "sub": catalog.goal_blurb(g),
                "icon": cards.GOAL_ICONS.get(g.key, "sparkles"),
                "tools": cards.tool_cards(g.tools),
            }
        return {"mode": "goals", "heading": t_or("start.goals", "Goals"), "sub": "", "tools": []}

    def _g_results(self) -> dict[str, object]:
        return self.results()

    def _g_goals(self) -> list[dict[str, str]]:
        return cards.goals()

    shown = Property("QVariantMap", _g_results, notify=resultsChanged)  # type: ignore[assignment]
    goals = Property("QVariantList", _g_goals, notify=resultsChanged)  # type: ignore[assignment]

    # ── a file ──────────────────────────────────────────────────────────────
    def _open(self, path: str) -> None:
        """*path* opened as the window opens files (so it joins Recent Files)."""
        shell = self.shell()
        if shell is not None and hasattr(shell, "open_paths"):
            shell.open_paths([path])
        else:
            self.load_file(path)
        self.recentChanged.emit()

    @Slot()
    def chooseFile(self) -> None:
        path = dialogs.ask_open("media_photos", title=t("start.choose_a_file"))
        if path:
            self._open(path)

    @Slot(str)
    def openRecentFile(self, path: str) -> None:
        if not os.path.isfile(path):
            dialogs.showwarning(
                t("files.file_not_found"), t("files.file_no_longer_exists_path", path=path)
            )
            self.recentChanged.emit()
            return
        self._open(path)

    def load_file(self, path: str) -> bool:
        info = ff.try_probe(path)
        if info is None or not (info.has_video or info.has_audio):
            self._file = None
            self._error = t_or(
                "start.cant_read", "Can't read {name} as video, audio or a picture."
            ).format(name=os.path.basename(path))
        else:
            self._file, self._error = (path, info), ""
            self.recentChanged.emit()
        self.fileChanged.emit()
        return True

    @Slot()
    def clearFile(self) -> None:
        self._file, self._error = None, ""
        self.fileChanged.emit()

    @property
    def file(self) -> str:
        return self._file[0] if self._file is not None else ""

    def _g_file(self) -> dict[str, str]:
        if self._file is None:
            return {}
        path, info = self._file
        return {
            "path": path,
            "name": os.path.basename(path),
            "about": catalog.describe(info),
            "icon": "film" if info.has_video else "music",
        }

    def _g_error(self) -> str:
        return self._error

    def suggestions(self) -> list[dict[str, str]]:
        if self._file is None:
            return []
        out: list[dict[str, str]] = []
        for name, reason in catalog.suggest(self._file[1]):
            card = cards.tool_card(name, reason)
            if card is not None:
                out.append(card)
        return out

    def _g_suggestions(self) -> list[dict[str, str]]:
        return self.suggestions()

    fileShown = Property("QVariantMap", _g_file, notify=fileChanged)  # type: ignore[assignment]
    fileError = Property(str, _g_error, notify=fileChanged)  # type: ignore[assignment]
    suggested = Property("QVariantList", _g_suggestions, notify=fileChanged)  # type: ignore[assignment]

    # ── recent ──────────────────────────────────────────────────────────────
    def recent_tools(self) -> list[dict[str, str]]:
        """Up to four of the tools used lately (newest first)."""
        shell = self.shell()
        used = (
            shell.recent_tools()
            if shell is not None and hasattr(shell, "recent_tools")
            else [v.value for v in tools.parse_all(settings.RECENT_TOOLS.get())]
        )
        return [c for c in (cards.recent_tool(k) for k in used) if c is not None][:4]

    def recent_files(self) -> list[dict[str, str]]:
        found = [p for p in settings.RECENT_FILES.get() if isinstance(p, str) and os.path.isfile(p)]
        return [{"path": p, "name": os.path.basename(p)} for p in found[:3]]

    def _g_recent_tools(self) -> list[dict[str, str]]:
        return self.recent_tools()

    def _g_recent_files(self) -> list[dict[str, str]]:
        return self.recent_files()

    recentTools = Property("QVariantList", _g_recent_tools, notify=recentChanged)  # type: ignore[assignment]
    recentFiles = Property("QVariantList", _g_recent_files, notify=recentChanged)  # type: ignore[assignment]
