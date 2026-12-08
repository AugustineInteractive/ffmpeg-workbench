"""gui/pages/transcoder/metadata_cleaner.py - Metadata Cleaner

Remove what a video or audio file says about you before sharing it: GPS
location, phone/camera model, dates, names and comments, software, chapter
titles, cover pictures and hidden telemetry tracks (GoPro / drone GPS logs).
Nothing is re-encoded - the picture and sound are copied as they are - and
rotation, HDR information and (optionally) track languages are kept.  Each
result is checked again afterwards (core/metaclean_run.py).

Everything found is removed unless the person unticks it in the list; new
tags (title, artist...) can be added to every file on the way.
"""

from __future__ import annotations

import os
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import metaclean as mc
from core import metaclean_run
from core.i18n import t, t_or
from core.queue_manager import TaskContext
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import FolderBox, Page
from gui.kit.var import BooleanVar, StringVar


class MetadataCleanerPage(Page):
    TOOL = ToolId.METADATA_CLEANER
    accepted_kinds = ("media", "image")

    rowsChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.files: list[str] = []
        self.findings: dict[str, list[mc.Finding]] = {}
        self.kept: dict[str, set[int]] = {}  # per file: the findings unticked (kept)
        self._chosen = ""  # the file selected in the list
        self.keep_lang = BooleanVar(True)
        self.keep_subs = BooleanVar(True)
        self.keep_chapters = BooleanVar(False)
        self.keep_cover = BooleanVar(False)
        self.deep = BooleanVar(False)
        self.tags_on = BooleanVar(False)
        self.tag_vars: dict[str, StringVar] = {key: StringVar() for key in mc.EDITABLE_TAGS}
        self.where_var = StringVar("next")
        self.folder_var = StringVar()
        self._folder_row = FolderBox(self.folder_var)
        self.main_action = self._clean

    # what the QML shows ────────────────────────────────────────────────────
    @staticmethod
    def _row_text(f: mc.Finding) -> str:
        return f"{mc.CATEGORY_TITLES.get(f.category, f.category)} · {f.name}"

    def _g_rows(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for path in self.files:
            found = self.findings.get(path, [])
            rows.append(
                {
                    "file": True,
                    "path": path,
                    "index": -1,
                    "text": os.path.basename(path),
                    "value": f"{len(found)} item(s) found" if found else "nothing personal found",
                    "tag": False,
                    "kept": False,
                    "selected": path == self._chosen,
                }
            )
            kept = self.kept.get(path, set())
            for i, f in enumerate(found):
                rows.append(
                    {
                        "file": False,
                        "path": path,
                        "index": i,
                        "text": self._row_text(f),
                        "value": f.value[:120],
                        "tag": bool(f.tag),
                        "kept": i in kept,
                        "selected": False,
                    }
                )
        return rows

    def _g_tag_fields(self) -> list[dict[str, Any]]:
        return [
            {"label": t(f"metadata_cleaner.tag_{key}"), "var": var}
            for key, var in self.tag_vars.items()
        ]

    def _g_count(self) -> int:
        return len(self.files)

    rows = Property("QVariantList", _g_rows, notify=rowsChanged)  # type: ignore[assignment]
    count = Property(int, _g_count, notify=rowsChanged)  # type: ignore[assignment]
    tagFields = Property("QVariantList", _g_tag_fields, constant=True)  # type: ignore[assignment]

    def new_tags(self) -> dict[str, str]:
        """The tags to add, when that's switched on (empty boxes left out)."""
        if not self.tags_on.get():
            return {}
        return {k: v.get().strip() for k, v in self.tag_vars.items() if v.get().strip()}

    # ── Keep or remove, one tag at a time ─────────────────────────────
    @Slot(str, int)
    def toggle(self, path: str, n: int) -> None:
        """Keep finding *n* of *path* if it was to be removed, and the other way round."""
        if path not in self.files:
            return
        self._chosen = path
        found = self.findings[path]
        if 0 <= n < len(found) and found[n].tag:
            self.kept.setdefault(path, set()).symmetric_difference_update({n})
        self.rowsChanged.emit()

    @Slot(str)
    def choose(self, path: str) -> None:
        self._chosen = path
        self.rowsChanged.emit()

    def keep_list(self, path: str) -> list[mc.Finding]:
        """The findings of *path* chosen to keep."""
        found = self.findings.get(path, [])
        return [found[i] for i in sorted(self.kept.get(path, set())) if i < len(found)]

    # ── Files ─────────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        if not os.path.isfile(path) or path in self.files:
            return True
        found = metaclean_run.findings(path)
        if found is None:
            self.log_line(
                t("metadata_cleaner.can_t_read_path_skipped", path=os.path.basename(path))
            )
            return True
        self.files.append(path)
        self.findings[path] = found
        self.rowsChanged.emit()
        return True

    @Slot()
    def add(self) -> None:
        for p in dialogs.ask_open_many("media_photos", title=t("metadata_cleaner.files_to_clean")):
            self.load_file(p)

    @Slot("QVariantList", result=bool)
    def drop(self, urls: list[Any]) -> bool:
        from gui.kit.page import _local_path

        for url in urls:
            self.load_file(_local_path(url))
        return bool(urls)

    @Slot()
    def remove(self) -> None:
        root = self._chosen
        if root in self.files:
            self.files.remove(root)
            self.findings.pop(root, None)
            self.kept.pop(root, None)
            self._chosen = ""
            self.rowsChanged.emit()

    @Slot()
    def clear(self) -> None:
        self.files.clear()
        self.findings.clear()
        self.kept.clear()
        self._chosen = ""
        self.rowsChanged.emit()

    # ── Clean ─────────────────────────────────────────────────────────
    def _folder(self) -> str | None:
        """Where the copies go (None: beside each original); "" when the folder is missing."""
        if self.where_var.get() != "folder":
            return None
        folder = self.folder_var.get().strip()
        if not folder:
            dialogs.showwarning(
                t("metadata_cleaner.folder"),
                t("metadata_cleaner.choose_the_folder_for_the_cleaned_files"),
            )
            return ""
        os.makedirs(folder, exist_ok=True)
        return folder

    def _clean(self) -> None:
        if not self.files:
            dialogs.showwarning(
                t("metadata_cleaner.nothing_to_clean"), t("metadata_cleaner.add_some_files_first")
            )
            return
        folder = self._folder()
        if folder == "":
            return
        opts: dict[str, bool] = dict(
            keep_language=self.keep_lang.get(),
            keep_subtitles=self.keep_subs.get(),
            keep_chapters=self.keep_chapters.get(),
            keep_cover=self.keep_cover.get(),
            deep=self.deep.get(),
        )
        files = list(self.files)
        jobs = metaclean_run.outputs(files, folder)
        keep = {src: self.keep_list(src) for src in files}
        removed = {src: len(self.findings.get(src, [])) - len(keep[src]) for src in files}
        tags = self.new_tags()

        def work(_p: object, _c: object, ctx: TaskContext) -> int:
            return metaclean_run.clean_all(ctx, jobs, opts, removed, keep, tags)

        out_label = jobs[0][1] if len(jobs) == 1 else os.path.dirname(jobs[0][1])
        common.queue_job(
            self,
            common.Job(
                name=t_or("metadata_cleaner.metadata_cleaner", "Metadata Cleaner")
                + f" ({len(jobs)} file(s))",
                out=out_label,
                work=work,
                inputs=files,
            ),
        )


__all__ = ["MetadataCleanerPage", "QObject"]
