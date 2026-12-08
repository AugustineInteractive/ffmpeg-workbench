"""gui/pages/cutting/batch_joiner.py - Batch Joiner

A queue of video files (added, dropped, put in order), optionally re-encoded to
one spec, then joined in order into a single file - losslessly when they match.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Sequence
from typing import Any, ClassVar

from PySide6.QtCore import Property, Signal, Slot

from core import concat, filekinds
from core import encoders as enc
from core import ffmpeg as ff
from core.drop_route import from_uri
from core.i18n import t, t_or
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.page import Page, SaveBox
from gui.kit.var import BooleanVar, StringVar

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".flv", ".m4v"}


def _natural(path: str) -> str:
    """clip2 before clip10."""
    return re.sub(r"\d+", lambda m: m.group().zfill(12), os.path.basename(path).lower())


def _dropped(url: Any) -> str:
    """A dropped file's path."""
    if hasattr(url, "isLocalFile") and url.isLocalFile():
        return str(url.toLocalFile())
    return from_uri(url.toString() if hasattr(url, "toString") else str(url))


def _mtime(path: str) -> str:
    return f"{os.path.getmtime(path) if os.path.exists(path) else 0.0:020.6f}"


class BatchJoinerPage(Page):
    TOOL = ToolId.BATCH_JOINER
    accepted_kinds: ClassVar[tuple[str, ...]] = ("video",)
    #: the output box's text has always been saved as out_var
    RECIPE_KEYS: ClassVar[dict[str, str]] = {"out_row.var": "out_var"}
    filesChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.file_paths: list[str] = []
        self._chosen = -1
        self.reencode_var = BooleanVar(False)
        self.chapters_var = BooleanVar(False)
        self.level_var = BooleanVar(False)
        self._res_choices = [
            ("first", t_or("batch_joiner.same_as_first", "Same as first clip")),
            ("largest", t_or("batch_joiner.largest_clip", "Largest clip")),
            ("3840x2160", "3840x2160"),
            ("2560x1440", "2560x1440"),
            ("1920x1080", "1920x1080"),
            ("1280x720", "1280x720"),
            ("854x480", "854x480"),
        ]
        self.res_var = StringVar(self._res_choices[0][1])
        self._fps_choices = [
            ("first", t_or("batch_joiner.same_as_first", "Same as first clip")),
            ("largest", t_or("batch_joiner.highest", "Highest")),
            *((r, r) for r in ("24", "25", "30", "50", "60")),
        ]
        self.fps_var = StringVar(self._fps_choices[0][1])
        self.crf_var = StringVar("18")
        self.audio_var = StringVar("192k")
        self.out_row = SaveBox(suggest=self._suggest)
        self.main_action = self._render

    @property
    def out_var(self) -> StringVar:
        return self.out_row.var

    def _suggest(self) -> str:
        return self.suggest_output(self.file_paths[0], "joined", ".mp4") if self.file_paths else ""

    # ── what the QML shows ──────────────────────────────────────────────────
    def _g_files(self) -> list[dict[str, Any]]:
        return [
            {"name": os.path.basename(p), "folder": os.path.dirname(p)} for p in self.file_paths
        ]

    def _g_chosen(self) -> int:
        return self._chosen

    files = Property("QVariantList", _g_files, notify=filesChanged)  # type: ignore[assignment]
    chosen = Property(int, _g_chosen, notify=filesChanged)  # type: ignore[assignment]

    def _g_res(self) -> list[str]:
        return [lbl for _k, lbl in self._res_choices]

    def _g_fps(self) -> list[str]:
        return [lbl for _k, lbl in self._fps_choices]

    resChoices = Property("QVariantList", _g_res, constant=True)  # type: ignore[assignment]
    fpsChoices = Property("QVariantList", _g_fps, constant=True)  # type: ignore[assignment]

    def _g_audio(self) -> list[str]:
        return ["96k", "128k", "192k", "256k", "320k"]

    audioChoices = Property("QVariantList", _g_audio, constant=True)  # type: ignore[assignment]

    @Slot(int)
    def choose(self, index: int) -> None:
        self._chosen = index if 0 <= index < len(self.file_paths) else -1
        self.filesChanged.emit()

    @Slot(str)
    def act(self, what: str) -> None:
        """A button under the list."""
        actions: dict[str, Callable[[], object]] = {
            "add": self._add_files,
            "folder": self._add_folder,
            "up": self._move_up,
            "down": self._move_down,
            "remove": self._remove_sel,
            "clear": self._clear,
            "name": self.sort_by_name,
            "date": self.sort_by_date,
        }
        actions[what]()

    @Slot("QVariantList", result=bool)
    def dropFiles(self, urls: Sequence[Any]) -> bool:
        paths = [p for p in (_dropped(u) for u in urls) if p and os.path.isfile(p)]
        self.add_paths(paths)
        return bool(paths)

    # ── the list ────────────────────────────────────────────────────────────
    def add_paths(self, paths: Sequence[str]) -> int:
        added = 0
        for p in paths:
            if p not in self.file_paths:
                self.file_paths.append(p)
                added += 1
        if added and not self.out_var.get().strip():
            self.out_var.set(self._suggest())
        self.filesChanged.emit()
        return added

    def _add_files(self) -> None:
        self.add_paths(dialogs.ask_open_many("video"))

    def _add_folder(self) -> None:
        folder = dialogs.ask_directory()
        if not folder:
            return
        names = sorted(
            f for f in os.listdir(folder) if os.path.splitext(f)[1].lower() in VIDEO_EXTS
        )
        self.add_paths([os.path.join(folder, f) for f in names])

    def _swap(self, i: int, j: int) -> None:
        self.file_paths[i], self.file_paths[j] = self.file_paths[j], self.file_paths[i]
        self._chosen = j
        self.filesChanged.emit()

    def _move_up(self) -> None:
        if self._chosen > 0:
            self._swap(self._chosen, self._chosen - 1)

    def _move_down(self) -> None:
        if 0 <= self._chosen < len(self.file_paths) - 1:
            self._swap(self._chosen, self._chosen + 1)

    def _remove_sel(self) -> None:
        if 0 <= self._chosen < len(self.file_paths):
            self.file_paths.pop(self._chosen)
            self._chosen = min(self._chosen, len(self.file_paths) - 1)
            self.filesChanged.emit()

    def _clear(self) -> None:
        self.file_paths.clear()
        self._chosen = -1
        self.filesChanged.emit()

    def _sort(self, key: Callable[[str], str]) -> None:
        self.file_paths.sort(key=key)
        self._chosen = -1
        self.filesChanged.emit()

    def sort_by_name(self) -> None:
        """Natural order: clip2 before clip10."""
        self._sort(_natural)

    def sort_by_date(self) -> None:
        """Oldest first (when each file was last changed - for camera files, when it was shot)."""
        self._sort(_mtime)

    def load_file(self, path: str) -> bool:
        if filekinds.kind_of(path) not in ("video", "media", ""):
            return False
        self.add_paths([path])
        return True

    # ── the join ────────────────────────────────────────────────────────────
    def _chaptered(self, cmd: list[str], pieces: list[concat.Piece]) -> list[str]:
        """*cmd* with a chapter per clip, when asked for."""
        return concat.add_clip_chapters(cmd, pieces) if self.chapters_var.get() else cmd

    @staticmethod
    def _choice(var: StringVar, choices: list[tuple[str, str]]) -> str:
        return {lbl: key for key, lbl in choices}.get(var.get(), choices[0][0])

    def _render(self) -> None:
        if len(self.file_paths) < 2:
            dialogs.showwarning(t("common.warning"), t("batch_joiner.msg_too_few_files"))
            return
        out = self.out_var.get().strip() or self._suggest()
        out = self.confirm_output(out, self.file_paths)
        if not out:
            return
        self.out_var.set(out)
        try:
            pieces = [concat.Piece.of(p) for p in self.file_paths]
        except ff.ProbeError as exc:
            dialogs.showerror(t("common.error"), str(exc))
            return
        if self.level_var.get() and not self.reencode_var.get():
            self.log_line(t("batch_joiner.even_volume_reencodes"))
        elif not self.reencode_var.get():
            problems = concat.copy_problems(pieces, out)
            if not problems:
                self._join_copy(pieces, out)
                return
            if not self._agree_to_reencode(problems):
                return
        self._join_reencode(pieces, out)

    def _agree_to_reencode(self, problems: list[str]) -> bool:
        """Say why the files can't be joined losslessly; offer to re-encode (and switch to it)."""
        msg = (
            t("batch_joiner.not_copyable")
            + "\n\n"
            + "\n".join("• " + p for p in problems[:8])
            + "\n\n"
            + t("batch_joiner.offer_reencode")
        )
        if not dialogs.askyesno(t("batch_joiner.files_differ"), msg):
            return False
        self.reencode_var.set(True)
        return True

    def _join_copy(self, pieces: list[concat.Piece], out: str) -> None:
        """Lossless: the streams copied one after another."""
        from core.paths import temp_dir

        list_path = os.path.join(temp_dir("join_"), "list.txt")
        cmd = self._chaptered(concat.copy_join_command(self.file_paths, out, list_path), pieces)
        self.log_line(
            t(
                "batch_joiner.lossless_join_of_pieces_files_out",
                pieces=len(pieces),
                out=os.path.basename(out),
            )
        )
        self._run(cmd, out, sum(p.length for p in pieces))

    def _run(self, cmd: list[str], out: str, duration: float) -> None:
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=duration,
            output=out,
            inputs=list(self.file_paths),
            name="Batch Joiner",
        )

    def _join_reencode(self, pieces: list[concat.Piece], out: str) -> None:
        """Every file made alike (size, rate, sound) and joined in one encode."""
        res_mode = self._choice(self.res_var, self._res_choices)
        fps_mode = self._choice(self.fps_var, self._fps_choices)
        W, H, fps = concat.target_geometry(pieces, res_mode)
        if fps_mode == "largest":
            fps = concat.target_geometry(pieces, "largest")[2]
        elif fps_mode != "first":
            fps = fps_mode
        container = os.path.splitext(out)[1].lstrip(".").lower() or "mp4"
        venc = enc.video(
            "vp9" if container == "webm" else "h264",
            "high",
            speed="balanced",
            hw="auto",
            container=container,
        )
        venc.set_quality(self.crf_var.get())
        cmd, total = concat.filter_join_command(
            pieces,
            out,
            size=(W, H),
            fps=fps,
            venc=venc,
            audio="level" if self.level_var.get() else "keep",
            audio_codec="opus" if container == "webm" else "aac",
            audio_bitrate=self.audio_var.get() or "192k",
        )
        cmd = self._chaptered(cmd, pieces)
        self.log_line(
            t(
                "batch_joiner.re_encoding_pieces_files_to_w_x",
                pieces=len(pieces),
                w=W,
                h=H,
                fps=fps,
                label=venc.label,
            )
        )
        self._run(cmd, out, total)
