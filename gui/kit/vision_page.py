"""gui/kit/vision_page.py - what the Vision tools' pages share (Background
Remover, Beauty & Skin): a source video, a before/after view whose "after"
side is made by Python a frame at a time, the encoder and output, and the
work run in the job queue.

A page subclasses :class:`VisionPage` and makes its settings in
:meth:`build_settings` (read into one object by :meth:`settings`), one preview
frame (:meth:`preview_frame`) and the job (:meth:`work`).  The settings are
copied whenever they change, and the preview and the job (other threads) use
that copy.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from core import ui
from core.i18n import t
from core.queue_manager import TaskContext
from gui.kit import common, dialogs
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import StringVar
from gui.kit.vision_gate import with_vision

if TYPE_CHECKING:
    from core.vision.frames import Output


class VisionPage(Page):
    #: set by each page
    SUFFIX = "out"
    NAME = ""  # the job's name in the queue
    CODECS: tuple[str, ...] = ("h264", "hevc", "vp9", "prores")

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._job: str | None = None
        self._ready = False
        self.chosen: Any = None  # the settings, copied on the window's thread
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.compare = Compare()
        self.build_settings()
        self.encoder = EncoderBox(codecs=self.CODECS)
        self.out_row = SaveBox(suggest=self.suggest)
        self.main_action = self._render
        self.settings_ready()

    # ── for the page to fill in ──────────────────────────────────────────────

    def build_settings(self) -> None:
        """The page's own settings (Vars and parts)."""

    def settings_ready(self) -> None:
        """Called once everything is made."""

    def settings(self) -> Any:
        """The page's settings as one plain object (read on the window's thread)."""
        raise NotImplementedError

    def preview_frame(self, path: str, at: float, max_side: int, chosen: Any) -> Any:
        """One finished frame (a BGR NumPy picture) - in a background thread,
        so it uses *chosen* (the settings), never the Vars."""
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
        with_vision(lambda: self._show(path))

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
            ui.after_cancel(self._job)
        self._job = self.after(300, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        self.chosen = self.settings()
        self.compare.view_after.refresh()

    # ── render ───────────────────────────────────────────────────────────────

    def _render(self) -> None:
        if common.check_source(self, self.src_row.path) is None:
            return
        with_vision(self._render_ready)

    def _render_ready(self) -> None:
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
            dialogs.showwarning(t("common.warning"), problem)
            return
        how = Output.using(self.encoder.video_encode(common.container_of(out)))

        def job(ctx: TaskContext) -> None:
            self.work(src, ctx.output(out), how, ctx, chosen)

        self.run_worker(
            job,
            on_done=lambda rc: self.show_result(rc, out),
            output=out,
            inputs=[src],
            name=self.NAME,
        )

    def load_file(self, path: str) -> bool:
        self.src_row.set(path)
        self.src_row.flush()
        return True
