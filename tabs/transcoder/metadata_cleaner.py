"""
tabs/transcoder/metadata_cleaner.py  -  Metadata Cleaner

Remove what a video or audio file says about you before sharing it: GPS
location, phone/camera model, dates, names and comments, software, chapter
titles, cover pictures and hidden telemetry tracks (GoPro / drone GPS logs).
Nothing is re-encoded - the picture and sound are copied as they are - and
rotation, HDR information and (optionally) track languages are kept.  Each
result is checked again afterwards.

Everything found is removed unless the person unticks it in the list; new
tags (title, artist...) can be added to every file on the way.
"""

from __future__ import annotations

import logging
import os
import tkinter as tk
from tkinter import messagebox, ttk

from core import metaclean as mc
from core import metaclean_run
from core.i18n import t, t_or
from core.queue_manager import TaskContext
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, BaseTab
from tabs.kit import dialogs
from tabs.kit.tktyped import linked_scrollbar, on_write, set_enabled
from tabs.widgets import FolderRow

REMOVE, KEEP = "☑", "☐"  # the tick in front of each tag: removed, or kept

logger = logging.getLogger("crossfader.system.metadata_cleaner")


# the job itself lives in core (the Qt page shares it)
_outputs = metaclean_run.outputs
_clean_one = metaclean_run.clean_one
_clean_photo = metaclean_run.clean_photo


class MetadataCleanerTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.files: list[str] = []
        self.findings: dict[str, list[mc.Finding]] = {}
        self.kept: dict[str, set[int]] = {}  # per file: the findings unticked (kept)
        self._build_ui()

    def _build_ui(self) -> None:
        self.make_header(
            self,
            t("metadata_cleaner.metadata_cleaner"),
            t("metadata_cleaner.remove_location_device_dates_and_names_from"),
            icon="🧹",
        )
        top = tk.Frame(self)
        top.pack(fill="x", padx=px(20), pady=px(10, 4))
        for label, cmd in (
            (t_or("metadata_cleaner.add_files", "Add files…"), self._add),
            (t_or("metadata_cleaner.remove", "Remove"), self._remove),
            (t_or("metadata_cleaner.clear", "Clear"), self._clear),
        ):
            tk.Button(top, text=label, command=cmd, relief="flat", cursor="hand2").pack(
                side="left", padx=px(0, 6)
            )
        tk.Label(top, text=t("converter.or_drop_files_here"), fg=CLR["fgdim"]).pack(
            side="left", padx=px(6)
        )
        tk.Label(top, text=t("metadata_cleaner.photos_too"), fg=CLR["fgdim"]).pack(
            side="left", padx=px(6)
        )

        mid = tk.Frame(self)
        mid.pack(fill="both", expand=True, padx=px(20), pady=px(4))
        self.tree = ttk.Treeview(mid, columns=("what",), show="tree headings", height=12)
        self.tree.heading("#0", text=t("metadata_cleaner.file_what_it_contains"))
        self.tree.heading("what", text=t("metadata_cleaner.value"))
        self.tree.column("#0", width=px(420))
        self.tree.column("what", width=px(420))
        sb = linked_scrollbar(mid, self.tree)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.tag_configure("kept", foreground=CLR["fgdim"])
        self.tree.bind("<Button-1>", self._clicked, add="+")
        self.tree.bind("<space>", lambda _e: self._toggle_selected())
        tk.Label(
            self,
            text=t("metadata_cleaner.everything_ticked_is_removed_click_a_line"),
            fg=CLR["fgdim"],
        ).pack(anchor="w", padx=px(20))

        self._build_keep()
        self._build_tags()
        self._build_output()

    def _build_keep(self) -> None:
        """What is kept whole: track languages, subtitles, chapters, the cover."""
        opt = tk.LabelFrame(self, text=t("metadata_cleaner.keep"), padx=px(12), pady=px(6))
        opt.pack(fill="x", padx=px(20), pady=px(4))
        self.keep_lang = tk.BooleanVar(value=True)
        self.keep_subs = tk.BooleanVar(value=True)
        self.keep_chapters = tk.BooleanVar(value=False)
        self.keep_cover = tk.BooleanVar(value=False)
        self.deep = tk.BooleanVar(value=False)
        for text, var in (
            (
                t_or(
                    "metadata_cleaner.track_languages_which_audio_is_english",
                    "Track languages (which audio is English…)",
                ),
                self.keep_lang,
            ),
            (t_or("metadata_cleaner.subtitles", "Subtitles"), self.keep_subs),
            (
                t_or("metadata_cleaner.chapters_and_their_titles", "Chapters and their titles"),
                self.keep_chapters,
            ),
            (t_or("metadata_cleaner.cover_picture", "Cover picture"), self.keep_cover),
        ):
            tk.Checkbutton(opt, text=text, variable=var).pack(side="left", padx=px(0, 12))
        tk.Checkbutton(
            self,
            text=t("metadata_cleaner.deep_clean_also_remove_encoder_notes_inside"),
            variable=self.deep,
        ).pack(anchor="w", padx=px(20))

    def _build_output(self) -> None:
        """Where the cleaned copies go, and the Clean button."""
        out = tk.Frame(self)
        out.pack(fill="x", padx=px(20), pady=px(4))
        self.where_var = tk.StringVar(value="next")
        tk.Radiobutton(
            out,
            text=t("metadata_cleaner.save_next_to_each_original_as_name"),
            variable=self.where_var,
            value="next",
        ).pack(side="left")
        tk.Radiobutton(
            out, text=t("metadata_cleaner.into_folder"), variable=self.where_var, value="folder"
        ).pack(side="left", padx=px(12, 0))
        self.folder_var = tk.StringVar()
        self._folder_row = FolderRow(
            out,
            "",
            self.folder_var,
            width=34,
            label_width=0,
            open_button=True,
            fallback=self.last_output,
        )
        self._folder_row.pack(side="left")
        on_write(
            self.where_var,
            lambda: set_enabled(self.where_var.get() == "folder", self._folder_row),
        )
        set_enabled(False, self._folder_row)
        self.btn = self.make_render_btn(
            self, t("metadata_cleaner.clean_files"), self._clean, width=24
        )
        self.btn.pack(pady=px(8))
        self.console = self.make_console_block(self, height=5, expand=False)

    def _build_tags(self) -> None:
        """Optional: new tags (title, artist...) written into every cleaned file."""
        self.tags_on = tk.BooleanVar(value=False)
        tk.Checkbutton(
            self,
            text=t("metadata_cleaner.also_add_or_change_tags_optional"),
            variable=self.tags_on,
            command=self._tags_toggled,
        ).pack(anchor="w", padx=px(20))
        self._tags_anchor = tk.Frame(self)  # where the boxes go when shown
        self._tags_anchor.pack(fill="x")
        self.tags_box = tk.Frame(self._tags_anchor)
        self.tag_vars: dict[str, tk.StringVar] = {}
        for i, key in enumerate(mc.EDITABLE_TAGS):
            var = self.tag_vars[key] = tk.StringVar()
            row, col = divmod(i, 2)
            tk.Label(self.tags_box, text=t(f"metadata_cleaner.tag_{key}"), anchor="e").grid(
                row=row, column=col * 2, sticky="e", padx=px(4, 4), pady=px(1)
            )
            tk.Entry(self.tags_box, textvariable=var, width=34).grid(
                row=row, column=col * 2 + 1, sticky="w", pady=px(1)
            )
        tk.Label(
            self.tags_box,
            text=t("metadata_cleaner.empty_boxes_add_nothing_the_tags_go"),
            fg=CLR["fgdim"],
        ).grid(row=len(mc.EDITABLE_TAGS) // 2 + 1, column=0, columnspan=4, sticky="w")

    def _tags_toggled(self) -> None:
        if self.tags_on.get():
            self.tags_box.pack(anchor="w", padx=px(40), pady=px(2, 4))
        else:
            self.tags_box.pack_forget()

    def new_tags(self) -> dict[str, str]:
        """The tags to add, when that's switched on (empty boxes left out)."""
        if not self.tags_on.get():
            return {}
        return {k: v.get().strip() for k, v in self.tag_vars.items() if v.get().strip()}

    # ── Keep or remove, one tag at a time ─────────────────────────────
    def _row_text(self, f: mc.Finding, kept: bool) -> str:
        title = f"{mc.CATEGORY_TITLES.get(f.category, f.category)} · {f.name}"
        if not f.tag:
            return title
        return f"{KEEP if kept else REMOVE}  {title}"

    def _clicked(self, event: tk.Event[tk.Misc]) -> None:
        iid = self.tree.identify_row(event.y)
        if iid and self.tree.identify_element(event.x, event.y) != "Treeitem.indicator":
            self.toggle(iid)

    def _toggle_selected(self) -> None:
        for iid in self.tree.selection():
            self.toggle(iid)

    def toggle(self, iid: str) -> None:
        """Keep the tag on row *iid* if it was to be removed, and the other way round."""
        path, _, n = iid.rpartition("::")
        if path not in self.files or not n.isdigit():
            return
        f = self.findings[path][int(n)]
        if not f.tag:
            return
        kept = self.kept.setdefault(path, set())
        kept.symmetric_difference_update({int(n)})
        on = int(n) in kept
        self.tree.item(iid, text=self._row_text(f, on), tags=("kept",) if on else ())

    def keep_list(self, path: str) -> list[mc.Finding]:
        """The findings of *path* chosen to keep."""
        found = self.findings.get(path, [])
        return [found[i] for i in sorted(self.kept.get(path, set())) if i < len(found)]

    # ── Files ─────────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        if not os.path.isfile(path) or path in self.files:
            return True
        found = self._findings(path)
        if found is None:
            self.log(
                self.console,
                t("metadata_cleaner.can_t_read_path_skipped", path=os.path.basename(path)),
            )
            return True
        self.files.append(path)
        self.findings[path] = found
        node = self.tree.insert(
            "",
            "end",
            iid=path,
            text=os.path.basename(path),
            values=(f"{len(found)} item(s) found" if found else "nothing personal found",),
            open=True,
        )
        for i, f in enumerate(found):
            self.tree.insert(
                node,
                "end",
                iid=f"{path}::{i}",
                text=self._row_text(f, False),
                values=(f.value[:120],),
            )
        return True

    @staticmethod
    def _findings(path: str) -> list[mc.Finding] | None:
        """What *path* gives away, or None when it can't be read."""
        return metaclean_run.findings(path)

    def _add(self) -> None:
        for p in dialogs.ask_open_many(
            "media_photos", title=t("metadata_cleaner.files_to_clean"), parent=self
        ):
            self.load_file(p)

    def _remove(self) -> None:
        for iid in self.tree.selection():
            root = iid if iid in self.files else self.tree.parent(iid)
            if root in self.files:
                self.files.remove(root)
                self.findings.pop(root, None)
                self.kept.pop(root, None)
                self.tree.delete(root)

    def _clear(self) -> None:
        self.files.clear()
        self.findings.clear()
        self.kept.clear()
        self.tree.delete(*self.tree.get_children())

    # ── Clean ─────────────────────────────────────────────────────────
    def _clean(self) -> None:
        if not self.files:
            messagebox.showwarning(
                t("metadata_cleaner.nothing_to_clean"),
                t("metadata_cleaner.add_some_files_first"),
                parent=self,
            )
            return
        folder = None
        if self.where_var.get() == "folder":
            folder = self.folder_var.get().strip()
            if not folder:
                messagebox.showwarning(
                    t("metadata_cleaner.folder"),
                    t("metadata_cleaner.choose_the_folder_for_the_cleaned_files"),
                    parent=self,
                )
                return
            os.makedirs(folder, exist_ok=True)
        opts: dict[str, bool] = dict(
            keep_language=self.keep_lang.get(),
            keep_subtitles=self.keep_subs.get(),
            keep_chapters=self.keep_chapters.get(),
            keep_cover=self.keep_cover.get(),
            deep=self.deep.get(),
        )
        files = list(self.files)
        jobs = _outputs(files, folder)
        keep = {src: self.keep_list(src) for src in files}
        removed = {src: len(self.findings.get(src, [])) - len(keep[src]) for src in files}
        tags = self.new_tags()

        def work(_p: object, _c: object, ctx: TaskContext) -> int:
            return metaclean_run.clean_all(ctx, jobs, opts, removed, keep, tags)

        out_label = jobs[0][1] if len(jobs) == 1 else os.path.dirname(jobs[0][1])
        common.queue_job(
            self,
            common.Job(
                name=f"Metadata Cleaner ({len(jobs)} file(s))",
                out=out_label,
                work=work,
                inputs=files,
            ),
            btn=self.btn,
            console=self.console,
        )
