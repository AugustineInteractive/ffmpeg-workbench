"""Thumbnail Maker: the page - the source, its boxes (panels.py) joined up, where
the picture is saved, and the render."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from typing import ClassVar

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import ui
from core.hardware import launch_preview
from core.i18n import t
from core.ops import thumbnail as th
from core.outputs import fresh_folder
from core.paths import temp_dir
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import StringVar
from gui.pages.social.thumbnail.panels import (
    Adjustments,
    BatchChoice,
    CaptionBox,
    FramePicker,
    SizeChoice,
    fmt_time,
)

logger = logging.getLogger("crossfader.social.thumbnail")


class ThumbnailPage(Page):
    """A frame of a video as a picture: sized for a platform, adjusted, captioned -
    or a frame every few seconds into a folder."""

    TOOL = ToolId.THUMBNAIL_MAKER
    accepted_kinds = ("video",)
    sourceChanged = Signal()

    #: the names 1.4 recipes saved these settings under (before they moved into boxes)
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "_frame.var": "_scrub_var",
        "_size.var": "_size_var",
        "_adjust.brightness": "_brightness",
        "_adjust.contrast": "_contrast",
        "_adjust.saturation": "_saturation",
        "_caption.use": "_use_text",
        "_caption.text": "_text_var",
        "_caption.size": "_text_size",
        "_caption.colour": "_text_colour",
        "_caption.place": "_text_pos",
        "_caption.outline": "_text_stroke",
        "_batch.on": "_batch_mode",
        "_batch.interval": "_batch_interval",
    }

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.file_path = ""
        self.duration = 0.0
        self._preview_job: str | None = None
        self._tmp: str | None = None  # where a caption's subtitle file goes
        self._src_var = StringVar()
        self.src_box = FileBox(self._src_var, kind="video", on_change=self._src_chosen)
        self._frame = FramePicker(source=lambda: (self.file_path, self.duration))
        self._size = SizeChoice(self._look_changed)
        self._adjust = Adjustments()
        self._caption = CaptionBox()
        self._batch = BatchChoice()
        self._out_var = StringVar()
        self._out_row = SaveBox(self._out_var, kind="image", ext=".png", suggest=self._suggest)
        self._fmt_var = StringVar("png")
        for var in (self._size.var, *self._adjust.variables(), *self._caption.variables()):
            var.trace_add("write", lambda *_: self._look_changed())
        self.main_action = self._render

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py)."""
        return {"suggest": self.suggest_frames}

    # what the QML shows ────────────────────────────────────────────────────
    def _g_formats(self) -> list[dict[str, str]]:
        return [{"value": code, "text": f.label} for code, f in th.PICTURE_FORMATS.items()]

    def _g_length(self) -> str:
        return fmt_time(self.duration) if self.file_path else ""

    formats = Property("QVariantList", _g_formats, constant=True)  # type: ignore[assignment]
    lengthText = Property(str, _g_length, notify=sourceChanged)  # type: ignore[assignment]

    # ── The frame ────────────────────────────────────────────────────
    @property
    def suggestions(self) -> list[float]:
        """The moments Suggest frames found (seconds)."""
        return self._frame.suggestions

    def suggest_frames(self) -> None:
        self._frame.suggest()

    def go_to(self, at: float) -> None:
        """Show the frame at *at* seconds."""
        self._frame.go_to(at)

    @Slot()
    def play_from_here(self) -> None:
        """The full-size preview, from the chosen frame."""
        if not self.file_path:
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return
        self.stop_preview()
        self.preview_proc = launch_preview(self.file_path, start_time=float(self._frame.var.get()))

    # ── The source ───────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        self._src_var.set(path)
        self._src_typed(force=True)
        return bool(self.file_path)

    def _src_chosen(self, _path: str) -> None:
        self._src_typed()

    def _src_typed(self, force: bool = False) -> None:
        p = self._src_var.get().strip()
        if p and os.path.isfile(p) and (force or p != self.file_path):
            info = ff.try_probe(p)
            if info is None or not info.has_video:
                return
            self.file_path = p
            self.duration = info.duration
            self._frame.load(p, self.duration)
            self.sourceChanged.emit()
            self._look_changed()

    def _look_changed(self) -> None:
        """Size, adjustments or text changed: refresh the preview (debounced)."""
        if self._preview_job is not None:
            ui.after_cancel(self._preview_job)
        self._preview_job = self.after(250, self._refresh_preview)

    def _refresh_preview(self) -> None:
        self._preview_job = None
        if self.file_path:
            self._frame.preview.set_filter(",".join(self._build_vf()))

    # ── Rendering ────────────────────────────────────────────────────
    def _suggest(self) -> str:
        src = self._src_var.get().strip()
        return self.suggest_output(src, "thumb", self._get_ext()) if src else ""

    def _render(self) -> None:
        src = self._src_var.get().strip()
        if not src or not os.path.isfile(src):
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return
        if src != self.file_path:
            self._src_typed()
        if self._batch.on.get():
            self._render_batch(src)
            return
        ext = self._get_ext()
        vf_parts = self._build_vf()
        out = self._out_var.get().strip() or self.suggest_output(src, "thumb", ext)
        out = os.path.splitext(out)[0] + ext  # the chosen format decides the extension
        out = self.confirm_output(out, [src], default_ext=ext)
        if not out:
            return
        self._out_var.set(out)
        pos = max(0.0, float(self._frame.var.get()))
        if pos >= self.duration - 0.5:
            pos = self.duration
        cmd = th.frame_cmd(src, pos, self.duration, vf_parts, self._get_format_args(), out)
        self.log_line(t("thumbnail.extracting_frame_at_pos", pos=fmt_time(pos)))
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=0.1,
            output=out,
            inputs=[src],
            name="Thumbnail",
        )

    def _render_batch(self, src: str) -> None:
        """A frame every few seconds, into a new folder."""
        ext = self._get_ext()
        vf_parts = self._build_vf()
        interval = self._batch.seconds(self.duration)
        if interval is None:
            dialogs.showwarning(
                t("common.warning"), t("thumbnail.the_interval_must_be_a_number_of")
            )
            return
        out_root = dialogs.ask_directory(title=t("thumbnail.choose_a_folder_for_the_thumbnails"))
        if not out_root:
            return
        base = os.path.splitext(os.path.basename(src))[0]
        out_dir = fresh_folder(out_root, f"{base} thumbnails")
        pattern = os.path.join(out_dir, base).replace("%", "%%") + f"_%04d{ext}"
        cmd = th.batch_cmd(src, interval, vf_parts, self._get_format_args(), pattern)
        self.log_line(
            t("thumbnail.batch_export_every_interval_g_s_out", interval=interval, out_dir=out_dir)
        )
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out_dir),
            duration=self.duration,
            output=out_dir,
            inputs=[src],
            name="Thumbnails",
        )

    def _build_vf(self) -> list[str]:
        caption = self._caption.caption()
        if caption is not None and self._tmp is None:
            self._tmp = temp_dir("thumb_")
        look = th.Look(
            size=self._size.size(),
            fit=self._size.fit.value,
            brightness=float(self._adjust.brightness.get()),
            contrast=float(self._adjust.contrast.get()),
            saturation=float(self._adjust.saturation.get()),
            caption=caption,
        )
        return th.look_filters(look, self._tmp if caption and self._tmp else "")

    def _get_ext(self) -> str:
        return th.PICTURE_FORMATS[self._fmt_var.get()].ext

    def _get_format_args(self) -> list[str]:
        return list(th.PICTURE_FORMATS[self._fmt_var.get()].args)
