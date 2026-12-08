"""
shell/files.py - getting files into the app: File › Open, Recent Files,
drag-and-drop and the command line all end in :meth:`FileOpener.open`.
"""

from __future__ import annotations

import importlib
import logging
import os
import tkinter as tk
from collections.abc import Callable
from tkinter import filedialog, messagebox
from typing import Any

from core import deps, settings
from core.drop_route import from_uri
from core.hardware import open_in_explorer, reveal_file
from core.i18n import t
from core.tools import Key, ToolId
from tabs.kit import dialogs, drop_route
from tabs.kit.contracts import AcceptsFiles
from tabs.kit.tktyped import split_list

logger = logging.getLogger("crossfader.shell")
MAX_RECENT = 10

#: Pages that are not tools: a file dropped on them goes to the Media Inspector.
_NOT_TOOLS = frozenset({ToolId.HOME, ToolId.SETTINGS})


def remember(path: str) -> None:
    """Put *path* at the top of Recent Files."""
    path = os.path.normpath(path)
    with settings.transaction() as data:
        recent = [
            r
            for r in data.get("recent_files", [])
            if isinstance(r, str) and os.path.normpath(r) != path
        ]
        data["recent_files"] = [path, *recent][:MAX_RECENT]


class FileOpener:
    """*current()* is (the open tool, its page); *show(tool)* opens a tool and returns its page."""

    def __init__(
        self,
        window: tk.Tk,
        recent_menu: tk.Menu,
        *,
        current: Callable[[], tuple[Key | None, tk.Misc | None]],
        show: Callable[[ToolId], tk.Misc | None],
        loaded: Callable[[str], object],
    ) -> None:
        self._window = window
        self._menu = recent_menu
        self._current = current
        self._show = show
        self._loaded = loaded
        self.drag_and_drop = False
        self.rebuild_menu()

    def open(self, paths: list[str]) -> bool:
        """Load files into the open tool; one that can't take them hands over
        to the Media Inspector.  True if something took the first file."""
        files = [os.path.abspath(p) for p in paths if p and os.path.isfile(p)]
        if not files:
            return False
        for path in files:
            remember(path)
        self.rebuild_menu()
        tool, page = self._current()
        accepted = False
        if tool not in _NOT_TOOLS and isinstance(page, AcceptsFiles):
            for path in files:
                try:
                    if drop_route.route(page, path):
                        accepted = True  # its own box (subtitles, a picture, music...)
                        continue
                    accepted = bool(page.load_file(path)) or accepted
                except Exception:  # a page's bug: log it, fall back to the inspector
                    logger.exception("load_file failed in %s", tool)
        if not accepted:
            inspector = self._show(ToolId.MEDIA_INSPECTOR)
            if isinstance(inspector, AcceptsFiles):
                accepted = bool(inspector.load_file(files[0]))
        if accepted:
            self._loaded(files[0])
        return accepted

    def ask(self) -> None:
        """File › Open."""
        paths = dialogs.ask_open_many(
            "media", title=t("files.open_media_files"), parent=self._window
        )
        if paths:
            self.open(list(paths))

    # ── Recent Files ──────────────────────────────────────────────────────────
    def rebuild_menu(self) -> None:
        menu = self._menu
        menu.delete(0, tk.END)
        recent = settings.RECENT_FILES.get()
        if not recent:
            menu.add_command(label=t("files.no_recent_files"), state="disabled")
            return
        for path in recent:
            menu.add_command(
                label=os.path.basename(path), command=lambda p=path: self._open_recent(p)
            )
        menu.add_separator()
        menu.add_command(label=t("files.clear_recent_files"), command=self.clear_recent)

    def _open_recent(self, path: str) -> None:
        if not os.path.isfile(path):
            messagebox.showwarning(
                t("files.file_not_found"),
                t("files.file_no_longer_exists_path", path=path),
                parent=self._window,
            )
            return
        self.open([path])

    def clear_recent(self) -> None:
        settings.RECENT_FILES.set([])
        self.rebuild_menu()

    # ── Drag-and-drop (Windows, Linux X11/XWayland, macOS) ───────────────────
    def accept_drops(self, *targets: tk.Misc) -> None:
        """Files dropped anywhere on *targets* open (a drop on a child widget
        reaches the nearest registered parent).  tkinterdnd2 adds its methods to
        widgets, not to the main window itself, so a window passed here stands
        for the parts it holds."""
        try:
            deps.ensure_libs_on_path()  # tkinterdnd2 ships in libs/, which isn't on the path by itself
            dnd: Any = importlib.import_module("tkinterdnd2")  # optional, and untyped

            dnd.TkinterDnD._require(self._window)  # noqa: SLF001 - tkinterdnd2's documented set-up call
        except Exception as exc:  # no tkdnd for this Tk: the app works without it
            logger.info("Drag-and-drop unavailable: %s", exc, exc_info=True)
            return
        widgets: list[tk.Misc] = []
        for widget in targets:
            if isinstance(widget, tk.BaseWidget):
                widgets.append(widget)
            else:
                # not its menus: registering one maps it as a window of its own
                # (a stray menu in the screen's corner on X11)
                widgets += [w for w in widget.winfo_children() if not isinstance(w, tk.Menu)]
        registered = 0
        for widget in dict.fromkeys(widgets):  # once each, in order
            try:
                target: Any = widget  # tkinterdnd2 adds these methods to every widget
                target.drop_target_register(dnd.DND_FILES)
                target.dnd_bind("<<Drop>>", self._dropped)
                registered += 1
            except Exception:  # one odd widget shouldn't cost the rest
                logger.debug("drop target %s", widget, exc_info=True)
        self.drag_and_drop = registered > 0
        if not registered:
            logger.info("Drag-and-drop unavailable: no widget took the drop target")

    def _dropped(self, event: tk.Event) -> str:
        data = str(getattr(event, "data", ""))
        try:
            paths = split_list(self._window, data)
        except tk.TclError:
            paths = [data]
        paths = [from_uri(p) for p in paths]
        self._window.after(10, lambda: self.open(paths))
        return str(getattr(event, "action", "copy"))


def open_output_folder(window: tk.Misc, page: tk.Misc | None) -> None:
    """The current tool's output: the saved file selected in its folder, else its
    folder, the default output folder, or one the person chooses."""
    folder = ""
    from core.outputs import saved_file

    for attr in ("_out_var", "out_var", "out_path_var"):  # a tool's output box, usually
        var = getattr(page, attr, None)
        if isinstance(var, tk.StringVar):
            value = var.get().strip()
            saved = saved_file(value) if value else ""
            if saved:  # what the tool saved, selected in its folder
                reveal_file(saved)
                return
            candidate = value if os.path.isdir(value) else os.path.dirname(value)
            if value and os.path.exists(candidate):
                folder = candidate
                break
    folder = folder or settings.DEFAULT_OUTPUT_FOLDER.get()
    if not folder or not os.path.exists(folder):
        folder = filedialog.askdirectory(title=t("shell_app.choose_folder_to_open"), parent=window)
    if folder and os.path.exists(folder):
        open_in_explorer(folder)
