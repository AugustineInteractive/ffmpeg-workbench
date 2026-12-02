"""
tabs/kit/vision_page.py - what the Vision tools' pages share (Background
Remover, Beauty & Skin): a source video, a before/after view whose "after"
side is made by Python a frame at a time, the encoder and output, and the
work run in the job queue.

A page subclasses :class:`VisionPage` and fills in its settings
(:meth:`build_settings`, read into one object by :meth:`settings`), one
preview frame (:meth:`preview_frame`) and the job (:meth:`work`).  Tk is
only read on its own thread: the settings are copied whenever they change,
and the preview and the job (other threads) use that copy.
"""

from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING, Any

from core.i18n import t, t_or
from core.queue_manager import TaskContext
from core.scaling import px
from tabs import common
from tabs.base_tab import BaseTab
from tabs.kit.vision_gate import with_vision
from tabs.widgets import CompareView, FileRow, output_section, scroll_body

if TYPE_CHECKING:
    from core.vision.frames import Output


class VisionPage(BaseTab):
    #: set by each page
    TITLE = ("", "")  # (key, English)
    BLURB = ("", "")
    ICON = "✨"
    AFTER = ("", "")
    RENDER = ("", "")
    SUFFIX = "out"
    TOOL = ""
    CODECS: tuple[str, ...] = ("h264", "hevc", "vp9", "prores")

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.src_var = tk.StringVar()
        self._job: str | None = None
        self._ready = False
        self.chosen: Any = None  # the settings, copied on the Tk thread
        self._build_ui()

    def _build_ui(self) -> None:
        self.make_header(self, t_or(*self.TITLE), t_or(*self.BLURB), icon=self.ICON)
        body = scroll_body(self)
        self.src_row = FileRow(
            body, t("common.source_video"), self.src_var, on_change=self._source_changed
        )
        self.src_row.pack(fill="x", padx=px(20), pady=px(10, 4))
        self.compare = CompareView(body, 400, 225, after_label=t_or(*self.AFTER))
        self.compare.pack(pady=px(4))
        self.compare.play_btn.pack_forget()  # the result is made a frame at a time
        self.build_settings(body)
        self.encoder, self.out_row = output_section(
            body, t("common.output_file"), self.CODECS, suggest=self.suggest
        )
        self.btn_render = self.make_render_btn(body, t_or(*self.RENDER), self._render, width=26)
        self.btn_render.pack(pady=px(8))
        self.console = self.make_console_block(body, height=5)
        self.settings_ready()

    # ── for the page to fill in ──────────────────────────────────────────────

    def build_settings(self, body: tk.Misc) -> None:
        """The page's own settings, between the preview and the output."""

    def settings_ready(self) -> None:
        """Called once everything is built."""

    def settings(self) -> Any:
        """The page's settings as one plain object (read on the Tk thread)."""
        raise NotImplementedError

    def preview_frame(self, path: str, at: float, max_side: int, chosen: Any) -> Any:
        """One finished frame (a BGR NumPy picture) - in a background thread,
        so it uses *chosen* (the settings), never the widgets."""
        raise NotImplementedError

    def check(self, out: str, chosen: Any) -> str:
        """A problem to show before starting ("" when there is none)."""
        return ""

    def work(self, src: str, part: str, how: Output, ctx: TaskContext, chosen: Any) -> None:
        """The job, in the queue's worker thread: write *part*."""
        raise NotImplementedError

    def suggest(self) -> str:
        src = self.src_row.path
        return self.suggest_output(src, self.SUFFIX, ".mp4") if src else ""

    # ── preview ──────────────────────────────────────────────────────────────

    def _source_changed(self, path: str) -> None:
        if not self.out_row.path:
            self.out_row.set(self.suggest())
        with_vision(self, lambda: self._show(path))

    def _show(self, path: str) -> None:
        self._ready = True
        self.chosen = self.settings()
        self.compare.view_after.make_frame = self._frame
        self.compare.load(path)

    def _frame(self, path: str, at: float, width: int, height: int) -> bytes | None:
        from core.vision import cv2

        cv = cv2()
        image = self.preview_frame(path, at, max(width, height), self.chosen)
        h, w = image.shape[:2]
        scale = min(width / w, height / h, 1.0)
        if scale < 1:
            image = cv.resize(image, (int(w * scale), int(h * scale)), interpolation=cv.INTER_AREA)
        ok, png = cv.imencode(".png", image)
        return bytes(png) if ok else None

    def changed(self) -> None:
        """A setting changed: make the preview again (after a short pause)."""
        if not self._ready:
            return
        if self._job is not None:
            self.after_cancel(self._job)
        self._job = self.after(300, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        self.chosen = self.settings()
        self.compare.view_after.refresh()

    # ── render ───────────────────────────────────────────────────────────────

    def _render(self) -> None:
        if common.check_source(self, self.src_row.path) is None:
            return
        with_vision(self, self._render_ready)

    def _render_ready(self) -> None:
        from tkinter import messagebox

        from core.vision.frames import Output

        src = self.src_row.path
        if not self.out_row.path:
            self.out_row.set(self.suggest())
        out = common.output_for(self, self.out_row, src, self.SUFFIX)
        if not out:
            return
        chosen = self.settings()
        problem = self.check(out, chosen)
        if problem:
            messagebox.showwarning(t("common.warning"), problem, parent=self)
            return
        how = Output.using(self.encoder.video_encode(common.container_of(out)))

        def job(ctx: TaskContext) -> None:
            self.work(src, ctx.output(out), how, ctx, chosen)

        self.run_worker(
            job,
            self.console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self.btn_render,
            output=out,
            inputs=[src],
            name=self.TOOL,
        )

    def load_file(self, path: str) -> bool:
        self.src_row.set(path)
        return True
