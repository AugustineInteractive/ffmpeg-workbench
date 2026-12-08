"""gui/shell.py - the window's Python side (QML sees it as ``App``).

It makes each tool's page the first time it is opened and keeps it (so a page
remembers what was set while the person looks elsewhere), says what's going on
in the status bar, tells QML when a job finished (a notice with Open and Show
in folder), and hands files dropped on the window to the page they belong to.
"""

from __future__ import annotations

import logging
import os
import traceback
from collections.abc import Sequence
from typing import Any

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from core import logs, recent
from core.hardware import open_in_explorer, reveal_file
from core.i18n import t
from core.tools import Key, ToolId, parse
from gui import registry
from gui.kit.page import Page, _local_path
from gui.visits import Visits

logger = logging.getLogger("crossfader.gui")


class BrokenPage(Page):
    """What the window shows when a tool's page can't be made (with why)."""

    def __init__(self, shell: Any, key: str, error: str) -> None:
        super().__init__(shell)
        self._key = key
        self._error = error

    def _get_error(self) -> str:
        return self._error

    def _get_key(self) -> str:
        return self._key

    error = Property(str, _get_error, constant=True)  # type: ignore[assignment]
    key = Property(str, _get_key, constant=True)  # type: ignore[assignment]


class Shell(QObject):
    """The window (QML's ``App``)."""

    statusChanged = Signal()
    currentChanged = Signal()
    notice = Signal(str, str, str)  # tone, text, path (a file to open / show)
    showRequested = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._pages: dict[str, Page] = {}
        self._status = ""
        self._tone = ""
        self._current = ""
        self.visits = Visits()

    # ── pages ───────────────────────────────────────────────────────────────
    @Slot(str, result=QObject)
    def page(self, key: str) -> Page:
        """*key*'s page, made the first time."""
        made = self._pages.get(key)
        if made is None:
            made = self._pages[key] = self._make(key)
        return made

    def _make(self, key: str) -> Page:
        tool = parse(key)
        spec = registry.spec_of(tool) if tool is not None else None
        if spec is None:
            return BrokenPage(self, key, "")  # not made yet: the "on its way" page
        try:
            return spec.load()(self)
        except Exception:
            logger.exception("the page for %s could not be made", key)
            return BrokenPage(self, key, traceback.format_exc(limit=6))

    @Slot(str, result=str)
    def pageQml(self, key: str) -> str:
        page = self.page(key)
        tool = parse(key)
        spec = registry.spec_of(tool) if tool is not None else None
        if isinstance(page, BrokenPage) or spec is None:
            return QUrl.fromLocalFile(os.path.join(registry.QML, "Missing.qml")).toString()
        return QUrl.fromLocalFile(spec.qml_path).toString()

    def pages(self) -> dict[str, Page]:
        return dict(self._pages)

    def show_page(self, tool: Key | str) -> Page | None:
        """Switch to *tool* (from a page: "open this in the Trimmer")."""
        key = tool.value if isinstance(tool, ToolId) else str(tool)
        self.showRequested.emit(key)
        return self.page(key)

    @Slot(str)
    def shown(self, key: str) -> None:
        """QML shows *key* now."""
        old = self._pages.get(self._current)
        if old is not None and self._current != key:
            old.on_hide()
        self._current = key
        self.visits.opened(key)
        self.currentChanged.emit()
        self.page(key).on_show()

    def recent_tools(self) -> list[str]:
        """The tools used lately, newest first."""
        return list(self.visits.recent)

    @Slot(result=str)
    def firstPage(self) -> str:
        """The page the window opens on (Settings > Defaults, "Start the app on")."""
        return recent.first_page(self.visits.recent)

    def _get_current(self) -> str:
        return self._current

    current = Property(str, _get_current, notify=currentChanged)  # type: ignore[assignment]

    def current_page(self) -> Page | None:
        return self._pages.get(self._current)

    # ── the status bar ──────────────────────────────────────────────────────
    def set_status(self, text: str, tone: str = "") -> None:
        self._status, self._tone = text, tone
        self.statusChanged.emit()

    def _get_status(self) -> str:
        return self._status

    def _get_tone(self) -> str:
        return self._tone

    status = Property(str, _get_status, notify=statusChanged)  # type: ignore[assignment]
    tone = Property(str, _get_tone, notify=statusChanged)  # type: ignore[assignment]

    # ── after a job ─────────────────────────────────────────────────────────
    def finished(self, page: Page, out_path: str) -> None:
        """A page's job made *out_path*: say so, with Open and Show in folder."""
        name = os.path.basename(out_path) if out_path else ""
        self.notice.emit("ok", t("common.complete") + (f"  {name}" if name else ""), out_path)

    @Slot(str)
    def openFile(self, path: str) -> None:
        if path:
            open_in_explorer(path)

    @Slot(str)
    def showInFolder(self, path: str) -> None:
        if path:
            reveal_file(path)

    # ── files dropped on the window ─────────────────────────────────────────
    @Slot("QVariantList", result=bool)
    def dropFiles(self, urls: Sequence[Any]) -> bool:
        """Files dropped anywhere on the window but a file box: the current page's."""
        page = self.current_page()
        if page is None:
            return False
        took = False
        for url in urls:
            path = _local_path(url)
            if path and os.path.exists(path):
                from gui.kit.drop_route import route

                took = route(page, path) or page.load_file(path) or took
        return took

    @Slot(str)
    def log(self, text: str) -> None:
        logs.get("gui").info(text)
