"""gui/pages/transcoder/proxy.py - Proxy Generator

Lightweight copies of camera files for smooth editing, made the way editors
expect them: short GOP or intra-frame codecs, even sizes, every audio track
as PCM in MOV, timecode and metadata kept, names that relink easily
(same name + suffix, or the same name in a "Proxy" folder).  Each file is
checked; failures are reported and never counted as done.  The clip's name and
timecode can be burnt into the picture, and clips that already have a proxy
can be skipped (so a folder can be run again as new cards come in).
"""

from __future__ import annotations

import os

from PySide6.QtCore import Property

from core.i18n import Labels, t
from core.ops import proxy as px_ops
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.file_list import FileList
from gui.kit.page import FolderBox, Page
from gui.kit.var import BooleanVar, StringVar

VIDEO_EXTS = (
    ".mp4",
    ".mov",
    ".mkv",
    ".mxf",
    ".avi",
    ".mts",
    ".m2ts",
    ".braw",
    ".r3d",
    ".mpg",
    ".webm",
    ".m4v",
)

#: how px_ops.PRESETS is shown (in the current language)
PRESET_LABELS = Labels("proxy.presets", {k: v.label for k, v in px_ops.PRESETS.items()})

#: how px_ops.SIZES is shown (in the current language)
SIZE_LABELS = Labels("proxy.sizes", {k: v[0] for k, v in px_ops.SIZES.items()})


def _camera_file(path: str) -> bool:
    name = os.path.basename(path).lower()
    return name.endswith(VIDEO_EXTS) and not name.startswith(".")


class ProxyGenPage(Page):
    TOOL = ToolId.PROXY_GENERATOR

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.files = FileList(
            kind="video", title=t("proxy.add_camera_files"), folder_filter=_camera_file
        )
        self.preset_var = StringVar(PRESET_LABELS["prores"])
        self.size_var = StringVar(SIZE_LABELS["half"])
        self.audio_var = BooleanVar(True)
        self.place_var = StringVar("folder")
        self.suffix_var = StringVar("_proxy")
        self.out_dir_var = StringVar()
        self._dir_row = FolderBox(self.out_dir_var)
        self.burn_in_var = BooleanVar(False)
        self.skip_var = BooleanVar(False)
        self.main_action = self._render

    @property
    def file_paths(self) -> list[str]:
        return self.files.paths

    def _g_presets(self) -> list[str]:
        return list(PRESET_LABELS.values())

    def _g_sizes(self) -> list[str]:
        return list(SIZE_LABELS.values())

    presetChoices = Property("QVariantList", _g_presets, constant=True)  # type: ignore[assignment]
    sizeChoices = Property("QVariantList", _g_sizes, constant=True)  # type: ignore[assignment]

    def load_file(self, path: str) -> bool:
        self.files.add(path)
        return True

    def _target(self, src: str, ext: str) -> str:
        base = os.path.splitext(os.path.basename(src))[0]
        place = self.place_var.get()
        if place == "folder":
            return os.path.join(os.path.dirname(src), "Proxy", base + ext)
        if place == "dir":
            folder = self.out_dir_var.get().strip()
            if not folder:
                raise ValueError("Choose the folder for the proxies.")
            return os.path.join(folder, base + ext)
        suffix = self.suffix_var.get().strip()
        if not suffix:
            raise ValueError(
                "Enter a suffix (or choose another place) so the originals are never replaced."
            )
        return os.path.join(os.path.dirname(src), base + suffix + ext)

    def _render(self) -> None:
        if not self.file_paths:
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return
        preset = PRESET_LABELS.code_of(self.preset_var.get(), "prores")
        size_key = SIZE_LABELS.code_of(self.size_var.get(), "half")
        ext = px_ops.PRESETS[preset].ext
        try:
            wanted = [(src, self._target(src, ext)) for src in self.file_paths]
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        jobs, skipped = px_ops.assign_outputs(wanted, skip_existing=self.skip_var.get())
        for src in skipped:
            self.log_line(t("proxy.skipped_has_one", name=os.path.basename(src)))
        if not jobs:
            dialogs.showinfo(t("tab.proxy_generator"), t("proxy.all_have_proxies"))
            return
        batch = px_ops.ProxyBatch(
            jobs=jobs,
            preset=preset,
            size=size_key,
            audio=self.audio_var.get(),
            burn_in=self.burn_in_var.get(),
        )
        common.queue_job(
            self,
            common.Job(
                name=f"Proxies ({len(jobs)} files)",
                out=os.path.dirname(jobs[0][1]),
                work=batch.run,
                inputs=[src for src, _out in jobs],
            ),
        )
