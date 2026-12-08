"""
tab_batch.py  ─  Batch Processor
Apply the same FFmpeg operation to an entire folder of videos at once.
Supports: re-encode, resize, extract audio, convert format.
Progress is shown per-file in the console.
"""

from __future__ import annotations

import logging
import os
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from core import automation as auto
from core.i18n import t, t_or
from core.ops import batch as batch_ops
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, BaseTab, make_header
from tabs.kit import dialogs
from tabs.kit.run_on_files import RunOnFiles
from tabs.kit.tktyped import linked_scrollbar, selected_rows
from tabs.widgets import FolderRow, output_box

logger = logging.getLogger("crossfader.system.batch")

# (id, label) - looked up by position, so translations can never mix them up
OPERATION_LIST = [
    ("reencode", t("batch.re_encode_h_264")),
    ("to_mp4", t("batch.convert_to_mp4")),
    ("audio_mp3", t("batch.extract_audio_mp3")),
    ("audio_aac", t("batch.extract_audio_aac")),
    ("resize", t("batch.resize_video")),
    ("loudness", t("batch.normalise_loudness")),
    ("strip_meta", t("webm_maker.strip_metadata_checkbox")),
    ("preset", t_or("batch.run_a_preset", "Run a saved preset (Preset Manager)")),
    ("downsize", t_or("batch.fit_a_size", "Fit a size limit (Universal Downsizer)")),
    ("tool", t("batch.run_a_tool")),
]
OPERATIONS = {label: key for key, label in OPERATION_LIST}  # kept for older callers
RESOLUTIONS = ["3840x2160", "2560x1440", "1920x1080", "1280x720", "854x480", "640x360"]


class BatchTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.input_files: list[str] = []
        #: a file's folder relative to the folder it was added from (with its subfolders)
        self.subdirs: dict[str, str] = {}
        self._cancel_flag = threading.Event()
        self._build_ui()

    # ─────────────────────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        make_header(self, t("tab.batch_processor"), t("batch.desc_subtitle"), icon="🗂")
        self._build_input_files()
        self._build_operation()
        self._build_preset_and_size()
        self._build_output_folder()
        self._build_controls()

    def _build_input_files(self) -> None:
        """Input files."""
        inp_lf = tk.LabelFrame(self, text=t("section.input_files"), padx=px(12), pady=px(8))
        inp_lf.pack(fill="both", expand=True, padx=px(20), pady=px(8))

        self.listbox = tk.Listbox(
            inp_lf,
            selectmode="extended",
            font=(MONO_FONT, 9),
            height=10,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectbackground=CLR["accent"],
            selectforeground="black",
            activestyle="dotbox",
        )
        sb = linked_scrollbar(inp_lf, self.listbox)
        self.listbox.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        btn_f = tk.Frame(self)
        btn_f.pack(pady=px(4))
        for txt, cmd, bg in [
            (t_or("batch.add_files", "➕ Add Files"), self._add_files, "#3A3A3A"),
            (t_or("batch.add_folder", "📁 Add Folder"), self._add_folder, "#3A3A3A"),
            (t_or("batch.remove_sel", "🗑 Remove Sel."), self._remove_sel, "#3A3A3A"),
            (t_or("batch.clear_all", "🧹 Clear All"), self._clear, "#3A3A3A"),
        ]:
            tk.Button(btn_f, text=txt, bg=bg, fg=CLR["fg"], width=14, command=cmd).pack(
                side="left", padx=px(4)
            )

        self.subfolders_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            self, text=t("batch.include_subfolders"), variable=self.subfolders_var
        ).pack()
        types_row = tk.Frame(self)
        types_row.pack()
        self.types_var = tk.StringVar(value="video, audio")
        tk.Label(types_row, text=t("batch.folder_types")).pack(side="left")
        tk.Entry(types_row, textvariable=self.types_var, width=24).pack(side="left", padx=px(4))
        self._count_lbl = tk.Label(
            self, text=t("batch.0_files_queued"), fg=CLR["fgdim"], font=(UI_FONT, 9)
        )
        self._count_lbl.pack()

    def _build_operation(self) -> None:
        """Operation."""
        op_lf = tk.LabelFrame(
            self, text=f"  {t('batch.operation_section')}  ", padx=px(14), pady=px(10)
        )
        op_lf.pack(fill="x", padx=px(20), pady=px(4))

        op_row = tk.Frame(op_lf)
        op_row.pack(fill="x", pady=px(4))
        tk.Label(op_row, text=t("batch.operation"), font=(UI_FONT, 10, "bold")).pack(side="left")
        self._op_var = tk.StringVar(value=next(iter(OPERATIONS.keys())))
        op_cb = ttk.Combobox(
            op_row,
            textvariable=self._op_var,
            values=list(OPERATIONS.keys()),
            state="readonly",
            width=28,
        )
        op_cb.pack(side="left", padx=px(8))
        op_cb.bind("<<ComboboxSelected>>", self._on_op_change)

        # Dynamic options frame
        self._op_opts = tk.Frame(op_lf)
        self._op_opts.pack(fill="x", pady=px(4))

        # CRF / preset (for re-encode)
        self._enc_row = tk.Frame(self._op_opts)
        tk.Label(self._enc_row, text=t("common.crf")).pack(side="left")
        self._crf_var = tk.StringVar(value="18")
        tk.Entry(self._enc_row, textvariable=self._crf_var, width=4, relief="flat").pack(
            side="left", padx=px(4)
        )
        tk.Label(self._enc_row, text=t("rotate_flip.preset")).pack(side="left")
        self._preset_var = tk.StringVar(value="fast")
        ttk.Combobox(
            self._enc_row,
            textvariable=self._preset_var,
            values=["ultrafast", "fast", "medium", "slow"],
            state="readonly",
            width=10,
        ).pack(side="left", padx=px(4))
        self._enc_row.pack(fill="x", pady=px(2))

        # Resolution (for resize)
        self._res_row = tk.Frame(self._op_opts)
        tk.Label(self._res_row, text=t("batch.target_resolution")).pack(side="left")
        self._res_var = tk.StringVar(value="1920x1080")
        ttk.Combobox(
            self._res_row,
            textvariable=self._res_var,
            values=RESOLUTIONS,
            state="readonly",
            width=12,
        ).pack(side="left", padx=px(4))
        tk.Label(
            self._res_row,
            text=t("batch.scale_down_keeps_aspect_ratio"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(side="left")

    def _build_preset_and_size(self) -> None:
        """A saved preset's name, a size limit, and a tool (or job file, or custom tab) to run."""
        from core.ops import presets as pr

        self.tools = RunOnFiles(self._op_opts, self)

        self._preset_row = tk.Frame(self._op_opts)
        tk.Label(self._preset_row, text=t_or("batch.preset", "Preset:")).pack(side="left")
        names = [str(p["name"]) for p in pr.load_presets()[0]]
        self._preset_name_var = tk.StringVar(value=names[0] if names else "")
        self._preset_box = ttk.Combobox(
            self._preset_row,
            textvariable=self._preset_name_var,
            values=names,
            state="readonly",
            width=40,
        )
        self._preset_box.pack(side="left", padx=px(4))
        self._size_row = tk.Frame(self._op_opts)
        tk.Label(self._size_row, text=t_or("batch.size_limit_mb", "Size limit (MB):")).pack(
            side="left"
        )
        self._mb_var = tk.StringVar(value="10")
        tk.Entry(self._size_row, textvariable=self._mb_var, width=6).pack(side="left", padx=px(4))

    def _build_output_folder(self) -> None:
        """Output folder."""
        out_lf = output_box(self)

        self._out_var = tk.StringVar()
        FolderRow(
            out_lf,
            t("common.output_folder"),
            self._out_var,
            open_button=True,
            fallback=self.last_output,
        ).pack(fill="x", pady=px(4))
        tk.Label(
            out_lf,
            text=t("batch.output_files_are_saved_as_originalname_batch_ext"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(anchor="w")
        self.skip_done_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            out_lf, text=t("batch.skip_files_already_done"), variable=self.skip_done_var
        ).pack(anchor="w")

    def _build_controls(self) -> None:
        """Controls."""
        ctrl_f = tk.Frame(self)
        ctrl_f.pack(pady=px(8))
        self.btn_render = self.make_render_btn(
            ctrl_f, t("batch.process_all_files"), self._run, width=24
        )
        self.btn_render.pack(side="left", padx=px(8))
        tk.Button(
            ctrl_f,
            text=t("batch.cancel"),
            bg=CLR["red"],
            fg="white",
            width=10,
            command=self._cancel,
        ).pack(side="left", padx=px(4))
        self._prog_lbl = tk.Label(ctrl_f, text="", fg=CLR["accent"], font=(UI_FONT, 10))
        self._prog_lbl.pack(side="left", padx=px(12))

        # Console
        self.console = self.make_console_block(self, height=8, padx=px(20), pady=px(4))

        self._on_op_change()

    # ─── File management ──────────────────────────────────────────────────
    def _add_files(self) -> None:
        for p in dialogs.ask_open_many("media", title=t("converter.add_files"), parent=self):
            if p not in self.input_files:
                self.input_files.append(p)
                self.listbox.insert(tk.END, f"  {os.path.basename(p)}")
        self._update_count()

    def _add_folder(self) -> None:
        folder = dialogs.askdirectory()
        if folder:
            self.add_folder(folder)

    def add_folder(self, folder: str) -> None:
        """Every file of the kinds in "File types" in *folder* - and, when "Include
        subfolders" is ticked, in the folders inside it, which the results then keep."""
        try:
            exts = auto.parse_types(self.types_var.get())
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        found = auto.matching_files(folder, exts, recursive=self.subfolders_var.get())
        for full, rel in found:
            if full not in self.input_files:
                self.input_files.append(full)
                if rel:
                    self.subdirs[full] = rel
                self.listbox.insert(tk.END, f"  {os.path.join(rel, os.path.basename(full))}")
        self._update_count()

    def _remove_sel(self) -> None:
        for i in reversed(selected_rows(self.listbox)):
            self.subdirs.pop(self.input_files.pop(i), None)
            self.listbox.delete(i)
        self._update_count()

    def _clear(self) -> None:
        self.input_files.clear()
        self.subdirs.clear()
        self.listbox.delete(0, tk.END)
        self._update_count()

    def _update_count(self) -> None:
        n = len(self.input_files)
        self._count_lbl.config(
            text=t("batch.n_file_value_queued", n=n, value="s" if n != 1 else "")
        )

    def load_file(self, path: str) -> bool:
        if os.path.isfile(path) and path not in self.input_files:
            self.input_files.append(path)
            self.listbox.insert(tk.END, f"  {os.path.basename(path)}")
            self._update_count()
        return True

    def _cancel(self) -> None:
        if self.tools.busy:
            self.tools.stop()
            self.cancel_render()  # every file's job
            self.log(self.console, t("batch.cancelling"))
            return
        tid = getattr(self, "_batch_tid", None)
        if tid:
            self.cancel_render(tid)  # stops the running file at once
            self.log(self.console, t("batch.cancelling"))

    # ─── Operation UI ─────────────────────────────────────────────────────
    def _op(self) -> str:
        labels = [label for _k, label in OPERATION_LIST]
        try:
            return OPERATION_LIST[labels.index(self._op_var.get())][0]
        except ValueError:
            return "reencode"

    def _on_op_change(self, *_: object) -> None:
        op = self._op()
        self._enc_row.pack_forget()
        self._res_row.pack_forget()
        self._preset_row.pack_forget()
        self._size_row.pack_forget()
        self.tools.frame.pack_forget()
        if op == "tool":
            self.tools.frame.pack(fill="x", pady=px(2))
        elif op == "preset":
            from core.ops import presets as pr

            self._preset_box.config(values=[str(p["name"]) for p in pr.load_presets()[0]])
            self._preset_row.pack(fill="x", pady=px(2))
        elif op == "downsize":
            self._size_row.pack(fill="x", pady=px(2))
        elif op in ("reencode", "to_mp4"):
            self._enc_row.pack(fill="x", pady=px(2))
        elif op == "resize":
            self._res_row.pack(fill="x", pady=px(2))
            self._enc_row.pack(fill="x", pady=px(2))

    # ─── Render ──────────────────────────────────────────────────────────
    def _run(self) -> None:
        from tabs import common

        if not self.input_files:
            messagebox.showwarning(
                t("common.warning"), t("batch.add_at_least_one_file_to_process"), parent=self
            )
            return
        out_dir = self._out_var.get().strip() or dialogs.askdirectory(
            title=t("batch.select_output_folder")
        )
        if not out_dir:
            return
        self._out_var.set(out_dir)
        if self._op() == "tool":
            self._run_tool(out_dir)
            return
        try:
            os.makedirs(out_dir, exist_ok=True)
            crf = int(common.number(self._crf_var.get(), t("webm_maker.crf_section"), 0, 51))
            mb = common.number(
                self._mb_var.get(), t_or("batch.size_limit", "Size limit"), 0.1, 100000
            )
        except (OSError, ValueError) as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        op = self._op()
        opts = {
            "crf": crf,
            "preset": self._preset_var.get(),
            "res": self._res_var.get(),
            "preset_name": self._preset_name_var.get(),
            "mb": mb,
            "skip_done": self.skip_done_var.get(),
        }
        files = self.input_files[:]
        taken = {os.path.normcase(os.path.abspath(f)) for f in files}

        subdirs = {f: self.subdirs[f] for f in files if f in self.subdirs}
        job = batch_ops.Batch(op, files, out_dir, opts, taken, subdirs)
        self._batch_tid = common.queue_job(
            self,
            common.Job(
                name=f"Batch: {len(files)} file(s)", out=out_dir, work=job.run, inputs=files
            ),
            btn=self.btn_render,
            console=self.console,
        )

    def _run_tool(self, out_dir: str) -> None:
        """Each file its own job: the chosen tool, preset, job file or custom tab."""
        files = self.input_files[:]
        subdirs = {f: self.subdirs[f] for f in files if f in self.subdirs}
        problem = self.tools.run(
            files, out_dir, subdirs, skip_done=self.skip_done_var.get(), log=self._say
        )
        if problem:
            messagebox.showwarning(t("common.warning"), problem, parent=self)

    def _say(self, line: str) -> None:
        self.log(self.console, line)

    def run_with(self, kind: str) -> None:
        """Run tool or custom tab *kind* on the files (a custom tab's "Run on a folder…")."""
        self._op_var.set(dict(OPERATION_LIST)["tool"])
        self._on_op_change()
        self.tools.chooser.choose(kind)
