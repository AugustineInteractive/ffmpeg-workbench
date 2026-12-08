"""gui/pages/transcoder/converter.py - Format Converter

Convert any number of files to another container or audio format.

Smart mode keeps every stream that the new format can hold exactly as it is
(no quality loss, very fast) and converts only what it cannot hold - e.g.
MKV(H.264 + DTS + SRT) -> MP4 copies the video, converts DTS to AAC and SRT to
MP4 text subtitles.  "Always re-encode" converts everything.

All audio tracks, subtitles, chapters and metadata are kept when the format
allows; outputs never overwrite anything (a free name is chosen) and each
file's result is checked - failures are reported, not counted as done.
The sound that is converted can be made smaller or better than usual (up to
320 kb/s); 5.1 / 7.1 sound is kept or mixed down to stereo, and AC-3 / DTS can
pass through untouched even when everything else is re-encoded.  A whole folder
can be added at once.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Property, Signal

from core.audio_keep import SoundChoice
from core.i18n import Labels, t
from core.ops.converter import AUDIO_QUALITY, FORMATS, ConvertBatch, quality_matters
from core.outputs import free_name
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.file_list import FileList
from gui.kit.page import FolderBox, Page
from gui.kit.sound_options import SoundOptions
from gui.kit.var import BooleanVar, StringVar

#: how FORMATS is shown (in the current language)
FORMAT_LABELS = Labels("converter.formats", {k: v[0] for k, v in FORMATS.items()})


def quality_labels() -> dict[str, str]:
    """code -> how converted sound's quality shows, in the current language."""
    return {code: t(f"converter.audio_quality.{code}") for code in AUDIO_QUALITY}


class FormatConverterPage(Page):
    TOOL = ToolId.FORMAT_CONVERTER

    formatChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.files = FileList(kind="media", title=t("converter.add_files"))
        self.fmt_var = StringVar(FORMAT_LABELS["mp4"])
        self.audio_quality_var = StringVar(quality_labels()["standard"])
        self.copy_var = BooleanVar(True)
        self.sound = SoundOptions()
        self.out_dir_var = StringVar()
        self.out_row = FolderBox(self.out_dir_var)
        self.fmt_var.trace_add("write", lambda *_: self.formatChanged.emit())
        self.main_action = self._render

    @property
    def file_paths(self) -> list[str]:
        return self.files.paths

    def _g_formats(self) -> list[str]:
        return list(FORMAT_LABELS.values())

    def _g_qualities(self) -> list[str]:
        return list(quality_labels().values())

    def _g_quality_matters(self) -> bool:
        """WAV and FLAC are lossless: no quality to choose."""
        return quality_matters(self._fmt())

    formatChoices = Property("QVariantList", _g_formats, constant=True)  # type: ignore[assignment]
    qualityChoices = Property("QVariantList", _g_qualities, constant=True)  # type: ignore[assignment]
    qualityMatters = Property(bool, _g_quality_matters, notify=formatChanged)  # type: ignore[assignment]

    def load_file(self, path: str) -> bool:
        self.files.add(path)
        return True

    def _fmt(self) -> str:
        return FORMAT_LABELS.code_of(self.fmt_var.get(), "mp4")

    def _render(self) -> None:
        if not self.file_paths:
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return
        fmt = self._fmt()
        out_dir = self.out_dir_var.get().strip()
        if out_dir and not os.path.isdir(out_dir):
            try:
                os.makedirs(out_dir, exist_ok=True)
            except OSError as exc:
                dialogs.showwarning(
                    t("common.warning"), t("converter.can_t_use_that_folder_exc", exc=exc)
                )
                return
        paths = self.file_paths[:]
        taken: set[str] = set()
        jobs: list[tuple[str, str]] = []
        for src in paths:
            base = os.path.splitext(os.path.basename(src))[0]
            out = free_name(
                os.path.join(out_dir or os.path.dirname(src), f"{base}.{fmt}"),
                taken | {os.path.normcase(os.path.abspath(p)) for p in paths},
            )
            taken.add(os.path.normcase(out))
            jobs.append((src, out))
        by_label = {label: code for code, label in quality_labels().items()}
        quality = by_label.get(self.audio_quality_var.get(), "standard")
        sound = SoundChoice(self.sound.choice(), self.sound.pass_through())
        batch = ConvertBatch(
            jobs=jobs, fmt=fmt, smart=self.copy_var.get(), audio_quality=quality, sound=sound
        )
        out_label = jobs[0][1] if len(jobs) == 1 else os.path.dirname(jobs[0][1])
        common.queue_job(
            self,
            common.Job(
                name=f"Convert {len(jobs)} file(s) to {fmt.upper()}",
                out=out_label,
                work=batch.run,
                inputs=paths,
            ),
        )
