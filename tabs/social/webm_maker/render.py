"""WebM Maker: turning the settings into an FFmpeg job, running it and reporting."""

from __future__ import annotations

import os
import tkinter as tk
from functools import partial
from tkinter import messagebox

from core import ffmpeg as ff
from core.i18n import t
from core.ops import webm
from core.queue_manager import Hooks
from tabs.social.webm_maker.controls import ControlsPart
from tabs.social.webm_maker.shared import AUDIO_OPTIONS, QUALITY_PRESETS


class RenderPart(ControlsPart):
    """WebM Maker: turning the settings into an FFmpeg job, running it and reporting."""

    # ═════════════════════════════════════════════════════════════════════════
    #  Render
    # ═════════════════════════════════════════════════════════════════════════
    def _cancel(self) -> None:
        if self._task_id:
            self.cancel_render(self._task_id)
            self.status_var.set("Cancelling…")

    def _ensure_probe(self, src: str) -> bool:
        """Make sure metadata belongs to *src* (typed paths can be newer than the probe)."""
        if self._src_path != src or not self._src_dur:
            self._apply_probe(src, ff.try_probe(src))
        return bool(self._src_dur)

    def _start_render(self) -> None:
        src = self.src_row.path
        if not src or not os.path.exists(src):
            messagebox.showwarning(
                t("common.warning"), t("webm_maker.load_a_source_file_first"), parent=self
            )
            return
        if not self._ensure_probe(src):
            messagebox.showwarning(
                t("common.warning"), t("webm_maker.load_a_source_file_first"), parent=self
            )
            return
        try:
            job = self._simple_job(src) if self._mode() == "simple" else self._advanced_job(src)
        except ValueError as exc:
            messagebox.showerror(t("common.error"), str(exc), parent=self)
            return
        if job is None:
            return
        out = self.confirm_output(
            self.out_row.path or self._suggest_out(), [src], default_ext=".webm"
        )
        if not out:
            return
        self.out_row.set(out)
        self._run_job(src, out, job)

    def _simple_job(self, src: str) -> webm.WebmJob | None:
        start, _end, eff = self._simple_trim()
        profile = self.simple_profile_var.get()
        label = webm.PROFILE_LABELS[profile]
        if start >= self._src_dur:
            raise ValueError(
                f"Trim start ({start:g}s) is past the end of the clip ({self._src_dur:.1f}s)."
            )
        if eff < 2.0:
            raise ValueError("Clip is too short to encode (< 2s).")
        cap = webm.PROFILE_DURATION_CAP_S[profile]
        if eff > cap:
            raise ValueError(
                f"Clip is {ff.format_time(eff, ms=False)} after trim, but the {label} profile "
                f"caps at {ff.format_time(cap, ms=False)}. Trim further or pick a smaller "
                f"profile."
            )
        job, st, warn = webm.simple_job(
            profile, start, eff, self._source(), self.simple_music_var.get()
        )
        if st.video_bitrate_kbps == webm.VIDEO_BITRATE_FLOOR:
            self._log("⚠ Video bitrate floored at 50 kbps; quality will be very poor.")
        if warn:
            self._log(warn)
        self._log(
            f"Simple · {label} · ~{st.video_bitrate_kbps} kbps video · "
            f"{st.audio_bitrate_kbps} kbps audio · max {st.target_max_dim}px · {st.fps_cap:g} fps"
        )
        return job

    def _source(self) -> webm.Source:
        return webm.Source(
            width=self._src_w,
            height=self._src_h,
            fps=self._src_fps,
            pixfmt=self._src_pixfmt,
            has_audio=self._src_has_audio,
        )

    def _trim_length(self) -> tuple[float, float]:
        """(start, seconds) of the trimmed part."""
        t_start, t_until = self.trim.span()
        t_end = t_until or 0.0  # 0: to the end
        if t_start >= self._src_dur:
            raise ValueError(f"Trim start ({t_start:g}s) is past the end of the clip.")
        eff = (t_end if t_end > t_start else self._src_dur) - t_start
        if eff <= 0.05:
            raise ValueError("The trimmed clip is empty.")
        return t_start, eff

    def _size_target(self, eff: float, audio_kbps: int) -> tuple[int, int, float]:
        """(byte cap, video kbps, MB) that fit the clip in the size limit."""
        try:
            size_mb = float(self.size_limit_var.get())
            assert size_mb > 0
        except (ValueError, AssertionError):
            raise ValueError("Enter a valid positive file-size target.") from None
        cap_bytes = int(size_mb * 1024 * 1024)
        budget = cap_bytes * 8 * 0.985 - audio_kbps * 1000 * eff  # ~1.5% container overhead
        return cap_bytes, max(50, min(int(budget / eff / 1000), 100_000)), size_mb

    def _crf(self) -> int:
        try:
            return int(self.crf_var.get())
        except (ValueError, tk.TclError):
            raise ValueError("CRF must be a whole number between 0 and 63.") from None

    def _advanced(self) -> webm.Advanced:
        """The advanced choices as set."""
        codec = self.codec_var.get()
        preset = next(p for p in QUALITY_PRESETS if p.label == self.quality_var.get())
        _, vp9_cpu, vp9_deadline, vp8_cpu, _crf_hint = preset
        size = None
        if not self.use_source_res_var.get():
            ow, oh = self.res_w_var.get(), self.res_h_var.get()
            if (ow, oh) != (self._src_w, self._src_h):
                size = (ow, oh)
        audio_codec = AUDIO_OPTIONS.get(self.audio_codec_var.get())
        return webm.Advanced(
            codec=codec,
            cpu_used=vp9_cpu if codec == "VP9" else vp8_cpu,
            deadline=vp9_deadline,
            two_pass=self.twopass_var.get(),
            tile_columns=self.tile_col_var.get(),
            row_mt=self.rowmt_var.get(),
            pixfmt=self.pixfmt.value.value,
            size=size,
            fps=self.fps_var.get(),
            audio_codec=audio_codec,
            audio_bitrate=self.audio_br_var.get(),
            strip_metadata=self.strip_meta_var.get(),
            loop=self.loop_var.get(),
        )

    def _advanced_job(self, src: str) -> webm.WebmJob:
        size_limited = self.size_limit_enabled_var.get()
        t_start, eff = self._trim_length()
        choices = self._advanced()
        audio_kbps = (
            int(choices.audio_bitrate.replace("k", "") or 128) if choices.audio_codec else 0
        )
        cap_bytes, bitrate, crf, size_mb = None, 0, 0, 0.0
        if size_limited:
            cap_bytes, bitrate, size_mb = self._size_target(eff, audio_kbps)
        else:
            crf = self._crf()
        job, warn = webm.advanced_job(
            choices, t_start, eff, self._source(), crf=crf, bitrate=bitrate, cap_bytes=cap_bytes
        )
        if warn:
            self._log(warn)
        self._log(
            f"Advanced · {choices.codec} · "
            + (f"{bitrate} kbps for {size_mb:g} MB" if size_limited else f"CRF {crf}")
            + f" · {eff:.1f}s"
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
        self._log(line)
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

    def _log(self, msg: str) -> None:
        self.log(self.console, msg)

    def _status(self, msg: str) -> None:
        self.call_ui(self.status_var.set, msg)
