"""WebM Maker: the page - the source, the Simple and Advanced tabs (simple.py,
advanced.py, resolution.py, extras.py), and the encode they make, queued with
its progress and result."""

from __future__ import annotations

import os
import tkinter as tk
from functools import partial
from tkinter import messagebox, ttk
from typing import ClassVar

from core import ffmpeg as ff
from core import tasks
from core.i18n import t, t_or
from core.ops import webm
from core.queue_manager import Hooks
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, BaseTab
from tabs.kit.time_fields import RangePicker
from tabs.kit.tktyped import current_tab
from tabs.social.webm_maker.advanced import CodecBox, SoundBox, TargetBox
from tabs.social.webm_maker.extras import ExtrasBox, trim_box
from tabs.social.webm_maker.resolution import ResolutionBox
from tabs.social.webm_maker.shared import Loaded
from tabs.social.webm_maker.simple import SimplePanel
from tabs.widgets import FileRow, save_section, scroll_body


class WebMTab(BaseTab):
    #: the names Builder recipes saved these settings under before they moved into boxes
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "simple.profile": "simple_profile_var",
        "simple.music": "simple_music_var",
        "simple.trim.start.var": "simple_trim.start.var",
        "simple.trim.end.var": "simple_trim.end.var",
        "target.limit_on": "size_limit_enabled_var",
        "target.size_mb": "size_limit_var",
        "target.crf": "crf_var",
        "target.quality": "quality_var",
        "codec.codec": "codec_var",
        "codec.two_pass": "twopass_var",
        "sound.codec": "audio_codec_var",
        "sound.bitrate": "audio_br_var",
        "res.use_source": "use_source_res_var",
        "res.lock": "lock_ar_var",
        "res.w.var": "res_w_var",
        "res.w.typed": "res_w_entry_var",
        "res.h.var": "res_h_var",
        "res.h.typed": "res_h_entry_var",
        "extras.fps": "fps_var",
        "extras.pixfmt._text": "pixfmt._text",
        "extras.strip_meta": "strip_meta_var",
        "extras.loop": "loop_var",
        "extras.tile_cols": "tile_col_var",
        "extras.row_mt": "rowmt_var",
    }

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.loaded = Loaded()  # what the source turned out to be
        self._task_id: str | None = None
        self._build_ui()

    def _say(self, msg: str) -> None:
        self.log(self.console, msg)

    def _build_ui(self) -> None:
        self.make_header(self, t("tab.webm_maker"), t("webm_maker.subtitle"), icon="🌐")
        outer = scroll_body(self)
        self._build_source(outer)
        self._build_settings(outer)
        self._build_output(outer)

    def _build_source(self, outer: tk.Frame) -> None:
        """The source file and what it is."""
        box = tk.LabelFrame(outer, text=t("section.source_file"), padx=px(14), pady=px(8))
        box.pack(fill="x", padx=px(18), pady=px(10, 4))
        self.src_var = tk.StringVar()
        self.src_row = FileRow(
            box, t("webm_maker.input"), self.src_var, on_change=self._source_changed
        )
        self.src_row.pack(fill="x")
        self._src_info = tk.Label(
            box, text=t("common.no_file_loaded"), fg=CLR["fgdim"], font=(MONO_FONT, 9)
        )
        self._src_info.pack(anchor="w", pady=px(4, 0))

    def _build_settings(self, outer: tk.Frame) -> None:
        """Simple and Advanced settings, in tabs."""
        self.notebook = ttk.Notebook(outer)
        self.notebook.pack(fill="x", padx=px(18), pady=px(4))
        simple = tk.Frame(self.notebook)
        advanced = tk.Frame(self.notebook)
        self.notebook.add(simple, text=t("webm_maker.simple"))
        self.notebook.add(advanced, text=t("webm_maker.advanced"))
        self.simple = SimplePanel(simple, self.loaded, lambda: self.src_row.path)
        self._build_advanced(advanced)
        self.notebook.bind("<<NotebookTabChanged>>", lambda _e: self._tab_changed())

    def _build_advanced(self, tab: tk.Misc) -> None:
        cols = tk.Frame(tab)
        cols.pack(fill="x", padx=px(8), pady=px(4))
        left = tk.Frame(cols)
        left.pack(side="left", fill="both", expand=True, padx=px(0, 6))
        right = tk.Frame(cols)
        right.pack(side="left", fill="both", expand=True, padx=px(6, 0))
        self.target = TargetBox(left, self.loaded, self._audio_kbps)
        self.codec = CodecBox(left, lambda: self.extras.follow_codec(self.codec.codec.get()))
        self.sound = SoundBox(left, self.target.update_budget)
        self.res = ResolutionBox(right, self.loaded)
        self.trim: RangePicker = trim_box(right, lambda: self.src_row.path)
        self.extras = ExtrasBox(right, self.add_tooltip)

    def _audio_kbps(self) -> int:
        """The sound's bitrate for the size budget (0 until its box is made)."""
        sound = getattr(self, "sound", None)
        return sound.kbps() if sound is not None else 0

    def _build_output(self, outer: tk.Frame) -> None:
        """Where the result goes, the buttons, progress and the log."""
        self.out_row = save_section(
            outer, t("webm_maker.save_as"), ext=".webm", suggest=self._suggest_out
        )
        self.out_var = self.out_row.var
        row = tk.Frame(outer)
        row.pack(pady=px(8))
        self.btn_render = self.make_render_btn(
            row, t("webm_maker.encode_simple"), self._start_render, width=26
        )
        self.btn_render.pack(side="left", padx=px(8))
        self.btn_cancel = tk.Button(
            row,
            text=t("webm_maker.cancel"),
            font=(UI_FONT, 10),
            bg=CLR["red"],
            fg="white",
            height=2,
            width=10,
            state="disabled",
            command=self._cancel,
        )
        self.btn_cancel.pack(side="left", padx=px(4))
        self.status_var = tk.StringVar(value=t_or("webm_maker.ready", "Ready."))
        tk.Label(
            outer, textvariable=self.status_var, fg=CLR["accent"], font=(UI_FONT, 10, "bold")
        ).pack()
        self.progress = ttk.Progressbar(outer, mode="determinate", length=px(600), maximum=100)
        self.progress.pack(pady=px(2, 6))
        self.console = self.make_console_block(outer, height=9, padx=px(18), pady=px(0, 8))
        self.res.follow_use_source()
        self.simple.update_estimate()

    def load_file(self, path: str) -> bool:
        self.src_var.set(path)
        return True

    # ── The source ───────────────────────────────────────────────────
    def _suggest_out(self) -> str:
        src = self.src_row.path
        return self.suggest_output(src, "web", ".webm") if src else ""

    def _source_changed(self, path: str) -> None:
        """Read again on every change (browse, typing, paste, drag-and-drop, recent files)."""
        tasks.submit(
            partial(ff.try_probe, path),
            on_done=lambda info: self._read(path, info),
            name="WebMProbe",
        )

    def _read(self, path: str, info: ff.MediaInfo | None) -> None:
        if path != self.src_row.path:
            return
        src = self.loaded
        if info is None or not info.has_video:
            src.path, src.duration = "", 0.0
            self._src_info.config(text=t("webm_maker.not_a_readable_video"), fg=CLR["red"])
            self.simple.update_estimate()
            return
        v = info.require_video()
        w, h = v.display_size
        src.path, src.width, src.height, src.duration = path, w, h, info.duration
        src.fps = round(v.fps or 0.0, 3)
        src.pixfmt = v.pix_fmt or ""
        src.has_audio = info.has_audio
        src.aspect = w / h if h else 1.0
        mins, secs = divmod(int(info.duration), 60)
        size_mb = os.path.getsize(path) / 1024 / 1024 if os.path.isfile(path) else 0
        self._src_info.config(
            text=t(
                "webm_maker.w_h_src_fps_g_fps_mins",
                w=w,
                h=h,
                src_fps=src.fps,
                mins=mins,
                secs=secs,
                size_mb=size_mb,
            ),
            fg=CLR["accent"],
        )
        self.res.set_size(w, h, sliders_to=True)
        self.extras.show_source_pixfmt(src.pixfmt)
        self.target.update_budget()
        self.simple.update_estimate()
        if not self.out_row.path:
            self.out_row.set(self._suggest_out())

    def _tab_changed(self) -> None:
        self.btn_render.config(text=t("webm_maker.encode_mode", mode=self._mode().title()))

    def _mode(self) -> str:
        try:
            return "simple" if current_tab(self.notebook) == 0 else "advanced"
        except tk.TclError:
            return "simple"

    # ── The encode ───────────────────────────────────────────────────
    def _cancel(self) -> None:
        if self._task_id:
            self.cancel_render(self._task_id)
            self.status_var.set("Cancelling…")

    def _start_render(self) -> None:
        src = self.src_row.path
        if not src or not os.path.exists(src):
            messagebox.showwarning(
                t("common.warning"), t("webm_maker.load_a_source_file_first"), parent=self
            )
            return
        if self.loaded.path != src or not self.loaded.duration:  # typed since it was read
            self._read(src, ff.try_probe(src))
        if not self.loaded.duration:
            messagebox.showwarning(
                t("common.warning"), t("webm_maker.load_a_source_file_first"), parent=self
            )
            return
        try:
            job = self.simple.job(self._say) if self._mode() == "simple" else self._advanced_job()
        except ValueError as exc:
            messagebox.showerror(t("common.error"), str(exc), parent=self)
            return
        out = self.confirm_output(
            self.out_row.path or self._suggest_out(), [src], default_ext=".webm"
        )
        if not out:
            return
        self.out_row.set(out)
        self._run_job(src, out, job)

    def _advanced(self) -> webm.Advanced:
        """The Advanced tab's choices as set."""
        codec = self.codec.codec.get()
        _, vp9_cpu, vp9_deadline, vp8_cpu, _crf = self.target.preset()
        return webm.Advanced(
            codec=codec,
            cpu_used=vp8_cpu if codec == "VP8" else vp9_cpu,
            deadline=vp9_deadline,
            two_pass=self.codec.two_pass.get(),
            tile_columns=self.extras.tile_cols.get(),
            row_mt=self.extras.row_mt.get(),
            pixfmt=self.extras.pixfmt.value.value,
            size=self.res.size(),
            fps=self.extras.fps.get(),
            audio_codec=self.sound.encoder(),
            audio_bitrate=self.sound.bitrate.get(),
            strip_metadata=self.extras.strip_meta.get(),
            loop=self.extras.loop.get(),
        )

    def _advanced_job(self) -> webm.WebmJob:
        size_limited = self.target.limit_on.get()
        start, until = self.trim.span()
        length = webm.trimmed(start, until, self.loaded.duration)
        webm.check_trim(start, length, self.loaded.duration)
        choices = self._advanced()
        audio_kbps = (
            int(choices.audio_bitrate.replace("k", "") or 128) if choices.audio_codec else 0
        )
        cap_bytes, bitrate, crf, size_mb = None, 0, 0, 0.0
        if size_limited:
            cap_bytes, bitrate, size_mb = webm.size_target(
                self.target.size_mb.get(), length, audio_kbps
            )
        else:
            crf = self.target.crf_value()
        job, warn = webm.advanced_job(
            choices,
            start,
            length,
            self.loaded.source(),
            crf=crf,
            bitrate=bitrate,
            cap_bytes=cap_bytes,
        )
        if warn:
            self._say(warn)
        self._say(
            f"Advanced · {choices.codec} · "
            + (f"{bitrate} kbps for {size_mb:g} MB" if size_limited else f"CRF {crf}")
            + f" · {length:.1f}s"
        )
        return job

    def _run_job(self, src: str, out: str, job: webm.WebmJob) -> None:
        self.btn_cancel.config(state="normal")
        self.btn_render.config(state="disabled")
        self.progress.config(value=0)
        self.status_var.set("Queued…")
        self._task_id = self.enqueue_render(
            "WebM Encode",
            out,
            work=webm.WebmEncode(src, job).run,
            expected_duration=job.dur,
            inputs=[src],
            hooks=Hooks(on_progress=self._job_progress, on_complete=partial(self._job_done, out)),
        )

    def _job_progress(self, tid: str, line: str) -> None:
        self._say(line)
        task = self.task(tid)
        if task is not None and task.fraction is not None:
            self.progress.config(value=task.fraction * 100)
            self.status_var.set(f"Encoding… {task.fraction * 100:.0f}%")

    def _job_done(self, out: str, tid: str, rc: int) -> None:
        self._task_id = None
        self.btn_render.config(state="normal")
        self.btn_cancel.config(state="disabled")
        self.progress.config(value=100 if rc == 0 else 0)
        self.last_task = self.task(tid)
        if rc == 0 and os.path.exists(out):
            mb = os.path.getsize(out) / 1024 / 1024
            self.status_var.set(f"✅  Done  →  {mb:.2f} MB  ({out})")
        elif rc == -1:
            self.status_var.set("Cancelled.")
        else:
            self.status_var.set("❌  Encode failed.")
        self.show_result(rc, out)
