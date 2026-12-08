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
from collections.abc import Callable, Sequence
from functools import partial
from typing import Any

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from core import custom_manage as manage
from core import logs, settings, ui
from core.custom_tabs import is_custom
from core.hardware import open_in_explorer, reveal_file
from core.i18n import t, t_or
from core.tools import SPECS, Key, ToolId, parse
from gui import registry
from gui.kit import dialogs, my_presets, reorder
from gui.kit.page import Page, _local_path
from gui.shortcuts import Shortcuts, help_text, key_text
from gui.versions import Versions
from gui.visits import Visits

MAX_RECENT = 10
#: pages that aren't tools: a file opened on them goes to the Media Inspector
#: (Start takes it: it suggests tools for it, as in 1.4)
_NOT_TOOLS = frozenset({ToolId.HOME.value, ToolId.SETTINGS.value})


def remember(path: str) -> None:
    """*path* at the top of Recent Files."""
    path = os.path.normpath(path)
    with settings.transaction() as data:
        recent = [
            r
            for r in data.get("recent_files", [])
            if isinstance(r, str) and os.path.normpath(r) != path
        ]
        data["recent_files"] = [path, *recent][:MAX_RECENT]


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
    recentChanged = Signal()
    searchRequested = Signal()
    fullScreenRequested = Signal()
    quitRequested = Signal()
    notice = Signal(str, str, str)  # tone, text, path (a file to open / show)
    showRequested = Signal(str)
    pageClosed = Signal(str)  # a page that's gone (a deleted custom tab): QML lets it go

    def __init__(self) -> None:
        super().__init__()
        self._pages: dict[str, Page] = {}
        self._status = ""
        self._tone = ""
        self._current = ""
        self.visits = Visits()
        self._versions = Versions(self.set_status)
        self._orders = reorder.Orders()
        self.shortcuts = Shortcuts(
            self.current_page, lambda: self._current or None, self._global_keys()
        )
        self._gone: list[Page] = []
        manage.on_change(self._custom_tabs_changed)

    # ── pages ───────────────────────────────────────────────────────────────
    @Slot(str, result=QObject)
    def page(self, key: str) -> Page:
        """*key*'s page, made the first time."""
        made = self._pages.get(key)
        if made is None:
            made = self._pages[key] = self._make(key)
            if not isinstance(made, BrokenPage) and key not in _NOT_TOOLS:
                my_presets.attach(made, key)
                reorder.attach(made, key)
        return made

    def _make(self, key: str) -> Page:
        spec = registry.spec_for(key)
        if spec is None:
            return BrokenPage(self, key, "")  # not made yet: the "on its way" page
        try:
            return spec.make(self, key)
        except Exception:
            logger.exception("the page for %s could not be made", key)
            return BrokenPage(self, key, traceback.format_exc(limit=6))

    @Slot(str, result=str)
    def pageQml(self, key: str) -> str:
        page = self.page(key)
        spec = registry.spec_for(key)
        if isinstance(page, BrokenPage) or spec is None:
            return QUrl.fromLocalFile(os.path.join(registry.QML, "Missing.qml")).toString()
        return QUrl.fromLocalFile(spec.qml_path).toString()

    def _custom_tabs_changed(self) -> None:
        """A custom tab was deleted: its page goes (and Home shows, if it was open)."""
        for key in [k for k in self._pages if is_custom(k) and manage.find(k) is None]:
            page = self._pages.pop(key)
            self._gone.append(page)  # kept a moment: its QML item goes first
            ui.after(5000, self._gone.clear)
            try:
                page.on_app_closing()
            except Exception:
                logger.exception("closing %s", key)
            if self._current == key:
                self._current = ""
                self.currentChanged.emit()
            self.pageClosed.emit(key)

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
        self.currentChanged.emit()
        self.visits.opened(key)
        self.page(key).on_show()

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

    @Slot(result=str)
    def firstPage(self) -> str:
        return self.visits.first_page()

    def recent_tools(self) -> list[str]:
        return list(self.visits.recent)

    # ── files: dropped, File > Open, Recent Files, the command line ─────────
    @Slot("QVariantList", result=bool)
    def dropFiles(self, urls: Sequence[Any]) -> bool:
        """Files dropped anywhere on the window but a file box."""
        return self.open_paths([p for p in (_local_path(u) for u in urls) if p])

    def open_paths(self, paths: list[str]) -> bool:
        """Files into the open tool (each into the box made for it); a tool that
        can't take them hands over to the Media Inspector.  True if one was taken."""
        from gui.kit.drop_route import route

        files = [os.path.abspath(p) for p in paths if p and os.path.isfile(p)]
        if not files:
            return False
        for path in files:
            remember(path)
        self.recentChanged.emit()
        page = self.current_page()
        accepted = False
        if page is not None and self._current not in _NOT_TOOLS:
            for path in files:
                try:
                    accepted = route(page, path) or bool(page.load_file(path)) or accepted
                except Exception:  # a page's bug: logged; the inspector takes the file
                    logger.exception("load_file failed in %s", self._current)
        if not accepted:
            inspector = self.show_page(ToolId.MEDIA_INSPECTOR)
            accepted = bool(inspector is not None and inspector.load_file(files[0]))
        if accepted:
            name = os.path.basename(files[0])
            self.set_status(t_or("app.status.loaded", "Loaded: {name}").format(name=name), "ok")
        return accepted

    @Slot()
    def askOpen(self) -> None:
        """File > Open."""
        paths = dialogs.ask_open_many("media", title=t("files.open_media_files"))
        if paths:
            self.open_paths(paths)

    def _get_recent(self) -> list[str]:
        return [p for p in settings.RECENT_FILES.get() if isinstance(p, str)]

    recentFiles = Property("QVariantList", _get_recent, notify=recentChanged)  # type: ignore[assignment]

    @Slot(str)
    def openRecent(self, path: str) -> None:
        if not os.path.isfile(path):
            dialogs.showwarning(
                t("files.file_not_found"), t("files.file_no_longer_exists_path", path=path)
            )
            return
        self.open_paths([path])

    @Slot()
    def clearRecent(self) -> None:
        settings.RECENT_FILES.set([])
        self.recentChanged.emit()

    # ── keys ──────────────────────────────────────────────────────────────────
    @Slot(int, int, result=bool)
    def keyPressed(self, key: int, modifiers: int) -> bool:
        """A key nothing on the page used: a shortcut, if it is one here."""
        return self.shortcuts.press(key_text(key, modifiers))

    def _global_keys(self) -> dict[str, Callable[[], object]]:
        """What the window-wide hotkeys do (core/hotkeys.py)."""
        keys: dict[str, Callable[[], object]] = {
            "global.open_file": self.askOpen,
            "global.settings": partial(self.show_page, ToolId.SETTINGS),
            "global.hotkeys": self.show_hotkeys,
            "global.find_tool": self.searchRequested.emit,
            "global.help": self.showShortcuts,
            "global.start_page": partial(self.show_page, ToolId.START),
            "global.home_page": partial(self.show_page, ToolId.HOME),
            "global.back": partial(self.visits.step, -1, self.show_page),
            "global.forward": partial(self.visits.step, 1, self.show_page),
            "global.output_folder": self.openOutputFolder,
            "global.full_screen": self.fullScreenRequested.emit,
            "global.quit": self.quitRequested.emit,
        }
        for spec in SPECS:
            keys[f"go.{spec.id.value}"] = partial(self.show_page, spec.id)
        return keys

    @Slot(str, result=str)
    def keyLabel(self, aid: str) -> str:
        """The key a menu item shows ("Ctrl+O")."""
        from core import hotkeys as hk

        return hk.label(aid) if aid in hk.BY_ID else ""

    @Slot()
    def showSystemInfo(self) -> None:
        page = self.show_page(ToolId.SETTINGS)
        show = getattr(page, "show_system_info", None)
        if callable(show):
            show()

    @Slot()
    def openLogs(self) -> None:
        from core.paths import log_dir

        open_in_explorer(log_dir())

    @Slot()
    def about(self) -> None:
        import platform

        from core import APP_NAME, APP_URL, APP_VERSION
        from core.ffmpeg import version_of

        dialogs.showinfo(
            t("shell_app.about_app_name", app_name=APP_NAME),
            t(
                "shell_app.app_name_version_app_version_a_free",
                app_name=APP_NAME,
                app_version=APP_VERSION,
                version_of=version_of(),
                system=platform.system(),
                machine=platform.machine(),
                app_url=APP_URL,
            ),
        )

    @Slot()
    def show_hotkeys(self) -> None:
        page = self.show_page(ToolId.SETTINGS)
        show = getattr(page, "show_hotkeys", None)
        if callable(show):
            show()

    @Slot()
    def showShortcuts(self) -> None:
        dialogs.showinfo(t("shell_app.keyboard_shortcuts"), help_text(self._current or None))

    @Slot()
    def openOutputFolder(self) -> None:
        """The open tool's output: what it saved, selected in its folder; else its
        output folder, the default one, or one the person chooses."""
        from core.outputs import saved_file

        page = self.current_page()
        folder = ""
        value = str(getattr(getattr(page, "out_row", None), "path", "") or "")
        if value:
            saved = saved_file(value)
            if saved:
                reveal_file(saved)
                return
            candidate = value if os.path.isdir(value) else os.path.dirname(value)
            folder = candidate if os.path.exists(candidate) else ""
        folder = folder or settings.DEFAULT_OUTPUT_FOLDER.get()
        if not folder or not os.path.exists(folder):
            folder = dialogs.ask_directory(t("shell_app.choose_folder_to_open"))
        if folder and os.path.exists(folder):
            open_in_explorer(folder)

    def _get_versions(self) -> QObject:
        return self._versions

    versions = Property(QObject, _get_versions, constant=True)  # type: ignore[assignment]

    def _get_orders(self) -> QObject:
        return self._orders

    orders = Property(QObject, _get_orders, constant=True)  # type: ignore[assignment]

    def set_ytdlp_status(self, version: str, path: str, force: bool = False) -> None:
        """The Video Downloader found yt-dlp."""
        self._versions.set_ytdlp(version, path, force)

    def started(self, *, watch_queue: bool = True) -> None:
        """The window is up: what's checked in the background starts."""
        self._versions.check_ffmpeg()
        if watch_queue:
            from gui.queue_watch import QueueWatch

            self.queue_watch = QueueWatch(
                quit_app=self.quitRequested.emit,
                show_queue=partial(self.show_page, ToolId.ENCODE_QUEUE),
                set_status=self.set_status,
            )

    @Slot()
    def restart(self) -> None:
        """Close the window (asking as closing does) and start the app again, with
        the same arguments (a new language takes effect)."""
        self._restart = True
        self.quitRequested.emit()

    def restart_wanted(self) -> bool:
        return bool(getattr(self, "_restart", False))

    @Slot(result=bool)
    def mayClose(self) -> bool:
        """Asked before the window closes: a page with unsaved work may say no, and
        running jobs are only abandoned after asking.  When it may close, everything
        is wound up (no program is left running)."""
        from core import proc, tasks
        from core.queue_manager import RenderQueueManager

        for page in self._pages.values():
            may = getattr(page, "may_close", None)
            if callable(may) and not may():
                return False
        queue = RenderQueueManager.get_instance()
        busy = queue.active_tasks()
        if busy and not dialogs.askyesno(
            t("shell_app.jobs_still_running"),
            t("shell_app.busy_render_job_s_are_still_running", busy=len(busy)),
        ):
            return False
        self.closing()
        queue.cancel_all()
        for page in self._pages.values():
            try:
                page.on_app_closing()
            except Exception:  # one page's clean-up failing must not stop the others
                logger.exception("on_app_closing failed in %s", type(page).__name__)
            page.stop_preview()
        tasks.shutdown()  # queued background jobs are dropped...
        proc.kill_all()  # ...and running ones end with their programs
        return True

    def closing(self) -> None:
        """The window is closing: what must be kept is kept."""
        self.visits.save_now()
        watch = getattr(self, "queue_watch", None)
        if watch is not None:
            watch.closing()

    @Slot(str)
    def log(self, text: str) -> None:
        logs.get("gui").info(text)
