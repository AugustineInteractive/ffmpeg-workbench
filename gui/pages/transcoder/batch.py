"""gui/pages/transcoder/batch.py - Batch Processor

The same operation on many files at once: re-encode, convert to MP4, take the
sound out (MP3 / AAC), resize, even out the loudness, strip the metadata, run a
saved preset or fit a size limit (core/ops/batch.py) - or run any tool, one of
its presets, the person's own preset or a job file on each file, each its own
job in the render queue (gui/kit/run_on_files.py).  A folder can be added with
its subfolders (the results keep the same folders), and files already done can
be skipped.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Property, Signal, Slot

from core import automation as auto
from core.i18n import t, t_or
from core.ops import batch as batch_ops
from core.ops import presets as pr
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.file_list import FileList
from gui.kit.page import FolderBox, Page
from gui.kit.run_on_files import RunOnFiles
from gui.kit.var import BooleanVar, StringVar


def operation_list() -> list[tuple[str, str]]:
    """(id, label) - looked up by position, so translations can never mix them up."""
    return [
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


RESOLUTIONS = ["3840x2160", "2560x1440", "1920x1080", "1280x720", "854x480", "640x360"]
SPEEDS = ["ultrafast", "fast", "medium", "slow"]


class BatchPage(Page):
    TOOL = ToolId.BATCH_PROCESSOR

    opChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        #: a file's folder relative to the folder it was added from (with its subfolders)
        self.subdirs: dict[str, str] = {}
        self._batch_tid = ""
        self.files = FileList(
            kind="media",
            title=t("converter.add_files"),
            on_add_folder=self.add_folder,
            on_change=self._files_changed,
        )
        self.subfolders_var = BooleanVar(False)
        self.types_var = StringVar("video, audio")
        self._op_var = StringVar(operation_list()[0][1])
        self._crf_var = StringVar("18")
        self._preset_var = StringVar("fast")
        self._res_var = StringVar("1920x1080")
        names = [str(p["name"]) for p in pr.load_presets()[0]]
        self._preset_name_var = StringVar(names[0] if names else "")
        self._mb_var = StringVar("10")
        self.tools = RunOnFiles(self)
        self._out_var = StringVar()
        self._out_var_box = FolderBox(self._out_var)
        self.skip_done_var = BooleanVar(False)
        self._op_var.trace_add("write", lambda *_: self.opChanged.emit())
        self.main_action = self._run

    @property
    def input_files(self) -> list[str]:
        return self.files.paths

    # what the QML shows ────────────────────────────────────────────────────
    def _g_ops(self) -> list[str]:
        return [label for _k, label in operation_list()]

    def _g_op(self) -> str:
        return self._op()

    def _g_presets(self) -> list[str]:
        return [str(p["name"]) for p in pr.load_presets()[0]]

    def _g_count(self) -> str:
        n = len(self.files.paths)
        return t("batch.n_file_value_queued", n=n, value="s" if n != 1 else "")

    def _g_resolutions(self) -> list[str]:
        return RESOLUTIONS

    def _g_speeds(self) -> list[str]:
        return SPEEDS

    opChoices = Property("QVariantList", _g_ops, constant=True)  # type: ignore[assignment]
    op = Property(str, _g_op, notify=opChanged)  # type: ignore[assignment]
    presetChoices = Property("QVariantList", _g_presets, notify=opChanged)  # type: ignore[assignment]
    countText = Property(str, _g_count, notify=opChanged)  # type: ignore[assignment]
    resolutionChoices = Property("QVariantList", _g_resolutions, constant=True)  # type: ignore[assignment]
    speedChoices = Property("QVariantList", _g_speeds, constant=True)  # type: ignore[assignment]

    def _files_changed(self) -> None:
        for gone in set(self.subdirs) - set(self.files.paths):
            del self.subdirs[gone]
        self.opChanged.emit()

    # ── files ───────────────────────────────────────────────────────────────
    def add_folder(self, folder: str) -> None:
        """Every file of the kinds in "File types" in *folder* - and, when "Include
        subfolders" is ticked, in the folders inside it, which the results then keep."""
        try:
            exts = auto.parse_types(self.types_var.get())
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        found = auto.matching_files(folder, exts, recursive=self.subfolders_var.get())
        for full, rel in found:
            if full not in self.files.paths:
                if rel:
                    self.subdirs[full] = rel
                self.files.add(full, os.path.join(rel, os.path.basename(full)))

    def load_file(self, path: str) -> bool:
        self.files.add(path)
        return True

    @Slot()
    def cancel_batch(self) -> None:
        if self.tools.busy:
            self.tools.stop()
            self.cancel_render()  # every file's job
            self.log_line(t("batch.cancelling"))
            return
        if self._batch_tid:
            self.cancel_render(self._batch_tid)  # stops the running file at once
            self.log_line(t("batch.cancelling"))

    def _op(self) -> str:
        ops = operation_list()
        labels = [label for _k, label in ops]
        try:
            return ops[labels.index(self._op_var.get())][0]
        except ValueError:
            return "reencode"

    def run_with(self, kind: str) -> None:
        """Run tool *kind* on the files (a custom tab's "Run on a folder…")."""
        self._op_var.set(dict(operation_list())["tool"])
        self.tools.chooser.choose(kind)

    # ── the run ─────────────────────────────────────────────────────────────
    def _run(self) -> None:
        if not self.files.paths:
            dialogs.showwarning(t("common.warning"), t("batch.add_at_least_one_file_to_process"))
            return
        out_dir = self._out_var.get().strip() or dialogs.ask_directory(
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
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        opts = {
            "crf": crf,
            "preset": self._preset_var.get(),
            "res": self._res_var.get(),
            "preset_name": self._preset_name_var.get(),
            "mb": mb,
            "skip_done": self.skip_done_var.get(),
        }
        files = self.files.paths[:]
        taken = {os.path.normcase(os.path.abspath(f)) for f in files}
        subdirs = {f: self.subdirs[f] for f in files if f in self.subdirs}
        job = batch_ops.Batch(self._op(), files, out_dir, opts, taken, subdirs)
        self._batch_tid = common.queue_job(
            self,
            common.Job(
                name=f"Batch: {len(files)} file(s)", out=out_dir, work=job.run, inputs=files
            ),
        )

    def _run_tool(self, out_dir: str) -> None:
        """Each file its own job: the chosen tool, preset or job file."""
        files = self.files.paths[:]
        subdirs = {f: self.subdirs[f] for f in files if f in self.subdirs}
        problem = self.tools.run(
            files, out_dir, subdirs, skip_done=self.skip_done_var.get(), log=self.log_line
        )
        if problem:
            dialogs.showwarning(t("common.warning"), problem)
