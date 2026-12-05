"""Thumbnail Maker: the page - the source, its panels (tabs/social/thumbnail/panels.py)
joined up, where the picture is saved, and the render."""

from __future__ import annotations

import logging
import os
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox
from typing import ClassVar

from core.hardware import launch_preview
from core.i18n import t
from core.ops import thumbnail as th
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, BaseTab
from tabs.kit import dialogs
from tabs.kit.contracts import ScrubTransport, Transport
from tabs.kit.tktyped import on_write, set_enabled
from tabs.social.thumbnail.panels import (
    Adjustments,
    BatchChoice,
    CaptionBox,
    FramePicker,
    SizeChoice,
    fmt_time,
)
from tabs.widgets import SaveRow, scroll_body

logger = logging.getLogger("crossfader.social.thumbnail")


class ThumbnailMakerTab(BaseTab):
    """A frame of a video as a picture: sized for a platform, adjusted, captioned -
    or a frame every few seconds into a folder."""

    #: the names Builder recipes saved these settings under before they moved into panels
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

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.file_path = ""
        self.duration = 0.0
        self.preview_proc = None
        self._preview_job: str | None = None
        self._tmp: str | None = None  # where a caption's subtitle file goes
        self._build_ui()
        for var in (self._size.var, *self._adjust.variables(), *self._caption.variables()):
            on_write(var, self._look_changed)

    def transport(self) -> Transport | None:  # tabs/kit/contracts.py
        return ScrubTransport(self._frame.scale, lambda: self.duration)

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py; tabs/kit/contracts.py HasHotkeys)."""
        return {"suggest": self.suggest_frames}

    # ── Building ─────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        self.make_header(self, t("tab.thumbnail_maker"), t("thumbnail.subtitle"), icon="🖼")
        # everything below the header scrolls: the page is taller than many screens
        body = scroll_body(self)
        self._build_source(body)
        self._frame = FramePicker(
            body, source=lambda: (self.file_path, self.duration), open_preview=self._play_from
        )
        self._size = SizeChoice(body, self._look_changed)
        self._adjust = Adjustments(body)
        self._caption = CaptionBox(body)
        self._batch = BatchChoice(body)
        self._build_output(body)
        bf = tk.Frame(body)
        bf.pack(pady=px(8))
        self.btn_render = self.make_render_btn(
            bf, "🖼  " + t("tab.thumbnail_maker"), self._render, width=26
        )
        self.btn_render.pack()
        self.console = self.make_console_block(body, height=4, padx=px(20), pady=px(4, 10))
        # in batch mode a folder is asked for: the interval applies, the output file doesn't
        on_write(self._batch.on, self._sync_batch)
        self._sync_batch()

    def _build_source(self, body: tk.Misc) -> None:
        row = tk.Frame(body)
        row.pack(fill="x", padx=px(20), pady=px(14, 4))
        tk.Label(row, text=t("common.source_video"), font=(UI_FONT, 10, "bold")).pack(side="left")
        self._src_var = tk.StringVar()
        tk.Entry(row, textvariable=self._src_var, width=55, relief="flat", font=(UI_FONT, 10)).pack(
            side="left", padx=px(8)
        )
        on_write(self._src_var, lambda: self.after(400, self._src_typed))
        tk.Button(
            row,
            text=t("btn.browse"),
            command=self._browse,
            cursor="hand2",
            relief="flat",
            font=(UI_FONT, 9),
        ).pack(side="left")
        self._dur_lbl = tk.Label(row, text="", fg=CLR["fgdim"], font=(MONO_FONT, 9))
        self._dur_lbl.pack(side="left", padx=px(10))

    def _build_output(self, body: tk.Misc) -> None:
        self._out_var = tk.StringVar()
        self._out_row = SaveRow(
            body, t("encode_queue.output_label"), self._out_var, kind="image", ext=self._get_ext
        )
        self._out_row.pack(fill="x", padx=px(20), pady=px(6))
        row = tk.Frame(body)
        row.pack(fill="x", padx=px(20), pady=px(2))
        tk.Label(row, text=t("common.format"), font=(UI_FONT, 10)).pack(side="left")
        self._fmt_var = tk.StringVar(value="png")
        for code, (label, _ext, _args) in th.PICTURE_FORMATS.items():
            tk.Radiobutton(
                row, text=label, variable=self._fmt_var, value=code, font=(UI_FONT, 10)
            ).pack(side="left", padx=px(8))

    def _sync_batch(self) -> None:
        batch = self._batch.on.get()
        set_enabled(batch, self._batch.interval_box)
        set_enabled(not batch, self._out_row)

    # ── The frame ────────────────────────────────────────────────────
    @property
    def suggestions(self) -> list[float]:
        """The moments ✨ Suggest frames found (seconds)."""
        return self._frame.suggestions

    def suggest_frames(self) -> None:
        self._frame.suggest()

    def go_to(self, at: float) -> None:
        """Show the frame at *at* seconds."""
        self._frame.go_to(at)

    def _play_from(self, pos: float) -> None:
        """The full-size preview, from the chosen frame."""
        if not self.file_path:
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if self.preview_proc:
            try:
                self.preview_proc.terminate()
            except OSError:
                logger.debug("_play_from: best-effort step failed", exc_info=True)
        self.preview_proc = launch_preview(self.file_path, start_time=pos)

    # ── The source ───────────────────────────────────────────────────
    def _browse(self) -> None:
        p = dialogs.ask_open("video", parent=self)
        if p:
            self._src_var.set(p)
            self._src_typed()

    def on_source_loaded(self, path: str) -> None:
        """Drag and drop / File > Open: the shared loader has already set the
        path, so load it here (the typed-path check would think it was done)."""
        self._src_typed(force=True)

    def _src_typed(self, force: bool = False) -> None:
        p = self._src_var.get().strip()
        if p and os.path.isfile(p) and (force or p != self.file_path):
            from core import ffmpeg as ff

            info = ff.try_probe(p)
            if info is None or not info.has_video:
                return
            self.file_path = p
            self.duration = info.duration
            self._dur_lbl.config(text=fmt_time(self.duration))
            self._frame.load(p, self.duration)
            self._look_changed()

    def _look_changed(self) -> None:
        """Size, adjustments or text changed: refresh the preview (debounced)."""
        if self._preview_job is not None:
            self.after_cancel(self._preview_job)
        self._preview_job = self.after(250, self._refresh_preview)

    def _refresh_preview(self) -> None:
        self._preview_job = None
        if self.file_path:
            self._frame.preview.set_filter(",".join(self._build_vf()))

    # ── Rendering ────────────────────────────────────────────────────
    def _render(self) -> None:
        src = self._src_var.get().strip()
        if not src or not os.path.isfile(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"), parent=self)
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
        pos = max(0.0, self._frame.var.get())
        if pos >= self.duration - 0.5:
            pos = self.duration
        cmd = th.frame_cmd(src, pos, self.duration, vf_parts, self._get_format_args(), out)
        self.log(self.console, t("thumbnail.extracting_frame_at_pos", pos=fmt_time(pos)))
        self.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self.btn_render,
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
            messagebox.showwarning(
                t("common.warning"), t("thumbnail.the_interval_must_be_a_number_of"), parent=self
            )
            return
        out_root = dialogs.ask_directory(
            title=t("thumbnail.choose_a_folder_for_the_thumbnails"), parent=self
        )
        if not out_root:
            return
        from core.outputs import fresh_folder

        base = os.path.splitext(os.path.basename(src))[0]
        out_dir = fresh_folder(out_root, f"{base} thumbnails")
        pattern = os.path.join(out_dir, base).replace("%", "%%") + f"_%04d{ext}"
        cmd = th.batch_cmd(src, interval, vf_parts, self._get_format_args(), pattern)
        self.log(
            self.console,
            t("thumbnail.batch_export_every_interval_g_s_out", interval=interval, out_dir=out_dir),
        )
        self.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.show_result(rc, out_dir),
            btn=self.btn_render,
            duration=self.duration,
            output=out_dir,
            inputs=[src],
            name="Thumbnails",
        )

    def _build_vf(self) -> list[str]:
        caption = self._caption.caption()
        if caption is not None and self._tmp is None:
            from core.paths import temp_dir

            self._tmp = temp_dir("thumb_")
        look = th.Look(
            size=self._size.size(),
            fit=self._size.fit.value,
            brightness=self._adjust.brightness.get(),
            contrast=self._adjust.contrast.get(),
            saturation=self._adjust.saturation.get(),
            caption=caption,
        )
        return th.look_filters(look, self._tmp if caption and self._tmp else "")

    def _get_ext(self) -> str:
        return th.PICTURE_FORMATS[self._fmt_var.get()].ext

    def _get_format_args(self) -> list[str]:
        return list(th.PICTURE_FORMATS[self._fmt_var.get()].args)
