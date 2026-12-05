"""Video Downloader: running yt-dlp and FFmpeg - download, re-encode, preview,
live recording, progress and cancelling."""

from __future__ import annotations

import contextlib
import logging
import os
import tempfile
import time
import tkinter as tk
from collections.abc import Callable
from datetime import datetime
from functools import partial
from tkinter import messagebox

from core import proc as _proc
from core import tasks
from core import ytdlp as ytdlp_core
from core.errors import ProcessError
from core.i18n import t
from core.ops import youtube as yto
from core.queue_manager import Hooks
from tabs.kit import dialogs
from tabs.social.youtube.fetch import FetchPart
from tabs.social.youtube.shared import (
    AUDIO_TYPES,
    DL_PROGRESS_RE,
    FFMPEG_TIME_RE,
    VIDEO_TYPES,
)

logger = logging.getLogger("crossfader.social.youtube")


class DownloadPart(FetchPart):
    """Video Downloader: running yt-dlp and FFmpeg - download, re-encode, preview,"""

    def _preview(self) -> None:
        url = self._url_var.get().strip()
        if not url:
            messagebox.showwarning(t("common.warning"), t("youtube.paste_a_video_url_first"))
            return
        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            self._open_browser()
            return
        self._btn_preview.config(state="disabled", text=t("youtube.loading"))
        self.log(self.console, t("log.youtube.resolving_stream_for_preview"))

        def _worker() -> None:
            try:
                from core import network as _net

                playlist = self._playlist_var.get()
                route = _net.tool_proxy(url)
                if route and route.startswith("socks"):
                    self.after(
                        0,
                        self.log_tagged,
                        self.console,
                        "▶ Preview isn't possible through a SOCKS/Tor proxy (the player can't use "
                        "one and would connect around it). Download the video instead.",
                        "warn",
                    )
                    return
                r = _proc.run(
                    yto.stream_url_argv(ytdlp, url, playlist=playlist),
                    timeout=25,
                    env=_net.subprocess_env(url=url),
                )
                lines = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
                if not lines:
                    message = t("youtube.could_not_resolve_stream_url_for_preview")
                    self.after(0, partial(self.log_tagged, self.console, message, "error"))
                    return
                stream_url = lines[0]
                self.preview_proc = _proc.spawn(
                    yto.stream_preview_cmd(stream_url),
                    env=_net.subprocess_env(),
                )
                self.after(
                    0, lambda: self.log_tagged(self.console, t("youtube.playing_in_ffplay"), "info")
                )
            except Exception as exc:  # the download reports whatever stopped it in its log
                logger.debug("_worker: best-effort step failed", exc_info=True)
                self.after(
                    0, partial(self.log_tagged, self.console, f"⚠ Preview error: {exc}", "error")
                )
            finally:
                self.after(
                    0, lambda: self._btn_preview.config(state="normal", text=t("youtube.preview"))
                )

        tasks.submit(_worker)

    def _start_record(self) -> None:
        url = self._url_var.get().strip()
        if not url:
            messagebox.showwarning(t("common.warning"), t("youtube.paste_a_live_stream_url_first"))
            return
        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            messagebox.showerror(t("common.error"), t("youtube.install_yt_dlp_first"))
            return
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        out_template = os.path.join(out_dir, f"recording_{ts}.%(ext)s")

        from core import network as _net

        try:
            cmd = yto.live_record_argv(ytdlp, url, out_template)
        except OSError as exc:
            messagebox.showwarning(t("common.warning"), _net.explain_error(exc), parent=self)
            return

        self.log(
            self.console,
            t("youtube.starting_live_recording_out_template", out_template=out_template),
        )
        self._btn_record.config(state="disabled", text=t("youtube.recording"))
        self._record_start = time.time()

        def _worker() -> None:
            try:
                self._record_proc = _proc.spawn(
                    cmd,
                    stdout=_proc.PIPE,
                    stderr=_proc.STDOUT,
                    text=True,
                    bufsize=1,
                    env=_net.subprocess_env(),
                )
                for line in _proc.lines(self._record_proc):
                    stripped = line.rstrip()
                    if stripped:
                        elapsed = int(time.time() - self._record_start)
                        h, r = divmod(elapsed, 3600)
                        m, s = divmod(r, 60)
                        et = f"[{h:02d}:{m:02d}:{s:02d}]"
                        self.after(0, partial(self.log, self.console, f"{et} {stripped}"))
            except (OSError, ProcessError) as exc:
                logger.debug("_worker: best-effort step failed", exc_info=True)
                self.after(
                    0, partial(self.log_tagged, self.console, f"⚠ Record error: {exc}", "error")
                )
            finally:
                self.after(
                    0, lambda: self._btn_record.config(state="normal", text=t("youtube.record"))
                )
                self._record_proc = None

        tasks.start_service(_worker, name="worker")

    def _stream_ytdlp(
        self,
        cmd: list[str],
        on_line: Callable[[str], object] | None = None,
        on_progress: Callable[[float, str, str, str], object] | None = None,
        on_done: Callable[[int], object] | None = None,
        url: str = "https://www.youtube.com/",
    ) -> None:
        """Run yt-dlp; parse progress lines; call callbacks. Blocks until done.
        Behind a Tor proxy, a block (bot check, 403/429) is retried through
        fresh Tor circuits - as many as set under Settings → Network."""
        rc = self._run_with_fresh_circuits(cmd, url, on_line=on_line, on_progress=on_progress)
        if on_done:
            self.after(0, partial(on_done, rc))

    def _run_with_fresh_circuits(
        self,
        cmd: list[str],
        url: str,
        *,
        on_line: Callable[[str], object] | None = None,
        on_progress: Callable[[float, str, str, str], object] | None = None,
        batch: bool = False,
    ) -> int:
        from core import network as _net

        tor = _net.tor_like_proxy(cmd)
        retries = _net.tor_retries() if tor else 0
        attempt = 0
        while True:
            rc, tail = self._run_ytdlp_once(
                cmd, url, on_line=on_line, on_progress=on_progress, batch=batch
            )
            if rc != 0 and tor and attempt >= retries and retries and _net.looks_blocked(tail):
                from core import sysproxy

                hint = (
                    "Tails can download directly for this session instead: Settings → Network → Tails."
                    if sysproxy.special_system() == "tails"
                    else "Raise the number of fresh-circuit retries, or choose another route, under Settings → "
                    "Network."
                )
                self.after(
                    0,
                    self.log_tagged,
                    self.console,
                    f"The site still blocked Tor after {retries} fresh circuits. {hint}",
                    "warn",
                )
            if (
                rc == 0
                or tor is None
                or attempt >= retries
                or getattr(self, "_cancel_requested", False)
                or not _net.looks_blocked(tail)
            ):
                return rc
            attempt += 1
            self.after(
                0,
                self.log_tagged,
                self.console,
                f"↻ The site blocked this Tor exit - trying a fresh Tor circuit ({attempt}/{retries})…",
                "warn",
            )
            cmd = yto.with_proxy(cmd, _net.fresh_circuit(tor, attempt))

    def _run_ytdlp_once(
        self,
        cmd: list[str],
        url: str,
        *,
        on_line: Callable[[str], object] | None = None,
        on_progress: Callable[[float, str, str, str], object] | None = None,
        batch: bool = False,
    ) -> tuple[int, list[str]]:
        """(returncode, last output lines)"""
        from collections import deque

        from core import network as _net
        from core.ytdlp import redact

        tail: deque[str] = deque(maxlen=40)
        prefix = "BATCH CMD: " if batch else "CMD: "
        self.after(
            0, lambda: self.log(self.console, prefix + " ".join(str(c) for c in redact(cmd)))
        )
        try:
            proc = _proc.spawn(
                cmd,
                stdout=_proc.PIPE,
                stderr=_proc.STDOUT,
                text=True,
                bufsize=1,
                env=_net.subprocess_env(url=url),
            )
            self._active_proc = proc
            for line in _proc.lines(proc):
                stripped = line.rstrip()
                if not stripped:
                    continue
                m = DL_PROGRESS_RE.search(stripped)
                if m and (on_progress or batch):
                    pct = float(m.group(1))
                    size, spd, eta = m.group(2).strip(), m.group(3).strip(), m.group(4).strip()
                    if batch:
                        self.after(0, partial(self._on_progress_update, pct, "-", spd, "-"))
                    elif on_progress is not None:
                        self.after(0, partial(on_progress, pct, size, spd, eta))
                else:
                    tail.append(stripped)
                    if on_line is not None:
                        self.after(0, partial(on_line, stripped))
                    else:
                        self.after(0, partial(self.log, self.console, stripped))
            rc = proc.returncode
        except (OSError, ProcessError) as exc:
            logger.debug("_run_ytdlp_once: best-effort step failed", exc_info=True)
            self.after(0, partial(self.log_tagged, self.console, f"⚠ yt-dlp error: {exc}", "error"))
            rc = 1
        finally:
            self._active_proc = None
        return rc, list(tail)

    def _on_progress_update(self, pct: float, size: str, speed: str, eta: str) -> None:
        self._progress["value"] = pct
        self._prog_status_var.set(f"{pct:.1f}%  {size}  {speed}/s  ETA {eta}")

    def _poll_route_banner(self) -> None:
        try:
            from core import tails

            on = tails.direct_enabled()
        except (ImportError, OSError):
            logger.debug("_poll_route_banner: best-effort step failed", exc_info=True)
            on = False
        try:
            if on and not self._route_banner.winfo_ismapped():
                outer = getattr(self, "_outer_frame", None)
                self._route_banner.pack(
                    fill="x", **({"before": outer} if outer is not None else {})
                )
            elif not on and self._route_banner.winfo_ismapped():
                self._route_banner.pack_forget()
            self.after(1500, self._poll_route_banner)
        except tk.TclError:
            pass

    def _cancel_download(self) -> None:
        # yt-dlp typically spawns ffmpeg (and optionally aria2c) as child
        # processes. proc.terminate() only kills yt-dlp itself, leaving the
        # children running and the download effectively continuing. Kill
        # the whole process tree instead.
        self._cancel_requested = True  # also stops fresh-circuit retries
        proc = self._active_proc
        if proc:
            try:
                self._kill_process_tree(proc)
            except OSError as exc:
                logger.debug("_cancel_download: best-effort step failed", exc_info=True)
                self.log_tagged(self.console, t("youtube.cancel_error_exc", exc=exc), "warn")
        self._batch_running = False
        self.log_tagged(self.console, t("youtube.download_cancelled"), "warn")
        self._reset_download_ui()

    def _kill_process_tree(self, proc: _proc.Popen[str]) -> None:
        """Stop *proc* and every child it started (never our own process
        group - the old killpg() on POSIX terminated the whole app)."""
        from core import ffmpeg as _ff

        _ff.kill_tree(proc)

    def _reset_download_ui(self) -> None:
        self._btn_dl.config(state="normal", text=t("youtube.download"))
        self._btn_cancel.config(state="disabled")
        self._progress["value"] = 0
        self._prog_status_var.set("")

    def _build_common_ytdlp_args(self) -> list[str]:
        """The tab's own options, after the app-wide network route (later wins)."""
        return yto.common_args(
            yto.Options(
                username=self._username_var.get().strip(),
                password=self._password_var.get().strip(),
                rate_limit=self._ratelimit_var.get().strip(),
                proxy=self._proxy_var.get().strip(),
                aria2c=self._use_aria2c_var.get(),
                chapters=self._embed_chapters_var.get(),
                metadata=self._embed_metadata_var.get(),
                sponsorblock=tuple(k for k, v in self._sb_vars.items() if v.get()),
                sponsorblock_mark=self._sb_action_var.get() == "mark",
                custom=self._custom_args_var.get().strip(),
            )
        )

    def _build_trim_args(self) -> list[str] | None:
        """Returns trim args or None. Returns False-y empty list if no trim."""
        if not self._trim_var.get():
            return []
        try:
            s0, s1 = self._section.span()
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc))
            return None
        if s1 is None:
            messagebox.showwarning(t("common.warning"), t("youtube.say_where_the_section_ends"))
            return None
        return yto.section_args(s0, s1)

    def _build_encode_cmd(self, inp: str, out: str, sub_path: str = "") -> list[str]:
        encode = yto.Encode(
            vcodec=self._vcodec_var.get(),
            crf=int(self._crf_var.get()),
            preset=self._preset_var.get(),
            container=self._container_var.get(),
            resolution=self._res.value,
            custom_size=self._custom_res_var.get(),
            acodec=self._acodec_var.get(),
            abitrate=self._abitrate_var.get(),
            sample_rate=self._asamplerate_var.get(),
        )
        return yto.encode_cmd(inp, out, encode, sub_path)

    def _download(self) -> None:
        url = self._url_var.get().strip()
        if not url:
            messagebox.showwarning(t("common.warning"), t("youtube.paste_a_video_url_first"))
            return
        out = self._out_var.get().strip()
        if not out:
            ext = self._save_as_code()
            out = dialogs.asksaveasfilename(
                defaultextension="." + ext,
                filetypes=[
                    (ext.upper(), f"*.{ext}"),
                    (t("youtube.all_files"), t("ducker.item_2")),
                ],
            )
        if not out:
            return
        self._out_var.set(out)
        typed = os.path.splitext(out)[1].lower().lstrip(".")
        if typed in VIDEO_TYPES + AUDIO_TYPES and typed != self._save_as_code():
            self._set_save_as(typed)  # "song.mp3" means sound only, whatever was chosen

        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            messagebox.showerror(
                t("common.error"),
                t("youtube.install_pip_install_yt_dlp_or_place"),
            )
            return

        trim_args = self._build_trim_args()
        if trim_args is None:
            return
        try:
            yto.check_route(ytdlp, url)  # offline? strict proxy not set up? say so now
        except OSError as exc:
            from core import network as _net

            messagebox.showwarning(t("common.warning"), _net.explain_error(exc), parent=self)
            return

        mode = self._dl_mode.get()
        self._cancel_requested = False
        self._btn_dl.config(state="disabled", text=t("youtube.downloading"))
        self._btn_cancel.config(state="normal")
        self._progress["value"] = 0
        self._prog_status_var.set("Starting…")

        if mode == "audio":
            tasks.submit(partial(self._run_audio_only, url, out, ytdlp, trim_args))
        elif mode == "encode":
            tasks.submit(partial(self._run_reencode, url, out, ytdlp, trim_args))
        else:
            tasks.submit(partial(self._run_direct_copy, url, out, ytdlp, trim_args))

    def _run_direct_copy(self, url: str, out: str, ytdlp: str, trim_args: list[str]) -> None:
        fmt_str = self._chosen_format()
        container = self._container_var.get()

        cmd = yto.download_argv(ytdlp, url, fmt_str, container, playlist=self._playlist_var.get())
        if self._dl_subs_var.get():
            cmd += yto.subtitle_args(
                self._sub_lang_var.get().replace("(auto) ", ""),
                self._sub_fmt_var.get(),
                auto=self._sub_auto_var.get(),
                embed=self._embed_subs_var.get(),
            )

        cmd += self._build_common_ytdlp_args()
        cmd += trim_args
        cmd += yto.output_args(out, url)

        self._stream_ytdlp(
            cmd,
            on_line=lambda s: self.log(self.console, s),
            on_progress=self._on_progress_update,
            on_done=lambda rc: self._on_single_done(rc, out),
            url=url,
        )

    def _run_audio_only(self, url: str, out: str, ytdlp: str, trim_args: list[str]) -> None:
        audio_fmt = self._audio_fmt_var.get()
        quality = self._audio_quality_var.get().split()[0]

        # Derive output path with audio extension
        base = os.path.splitext(out)[0]
        audio_out = base + "." + audio_fmt

        cmd = yto.audio_argv(
            ytdlp,
            url,
            audio_fmt,
            quality,
            playlist=self._playlist_var.get(),
            thumbnail=self._embed_thumb_var.get(),
            metadata=self._add_metadata_var.get(),
        )

        cmd += self._build_common_ytdlp_args()
        cmd += trim_args
        cmd += yto.output_args(audio_out, url)

        # Mirror the post-processed audio path back into the box, and treat
        # it as still auto-managed so the next fetched URL refreshes it.
        def _sync_audio_out(p: str = audio_out) -> None:
            self._out_var.set(p)
            self._last_auto_out = p

        self.after(0, _sync_audio_out)
        self._stream_ytdlp(
            cmd,
            on_line=lambda s: self.log(self.console, s),
            on_progress=self._on_progress_update,
            on_done=lambda rc: self._on_single_done(rc, audio_out),
            url=url,
        )

    def _run_reencode(self, url: str, out: str, ytdlp: str, trim_args: list[str]) -> None:
        tmp = os.path.join(tempfile.gettempdir(), f"_cf_yt_tmp_{os.getpid()}.mkv")

        cmd = yto.download_argv(ytdlp, url, yto.BEST, "mkv", playlist=self._playlist_var.get())
        cmd += self._build_common_ytdlp_args()
        cmd += trim_args
        cmd += yto.output_args(tmp, url)

        # Phase 1: download
        self.after(0, lambda: self.log(self.console, t("log.youtube.downloading_best_quality")))

        def _dl_done(rc: int) -> None:
            if rc != 0:
                self.log_tagged(self.console, t("youtube.download_failed_code_rc", rc=rc), "error")
                self._reset_download_ui()
                return
            self.log(self.console, t("log.youtube.re_encoding_with_ffmpeg"))
            self._btn_dl.config(text=t("youtube.encoding"))
            self._progress["value"] = 0
            self._prog_status_var.set("Encoding…")

            # Phase 2: optional sub burn-in
            sub_path = ""
            if self._dl_subs_var.get() and self._burn_subs_var.get():
                sub_path = self._download_sub_for_burn(url, ytdlp)

            enc_cmd = self._build_encode_cmd(tmp, out, sub_path=sub_path)
            tasks.submit(partial(self._run_ffmpeg_encode, enc_cmd, tmp, out))

        self._stream_ytdlp(
            cmd,
            on_line=lambda s: self.log(self.console, s),
            on_progress=self._on_progress_update,
            on_done=_dl_done,
        )

    def _download_sub_for_burn(self, url: str, ytdlp: str) -> str:
        """Download subtitle to a temp file and return the path."""
        lang = self._sub_lang_var.get().replace("(auto) ", "")
        sub_fmt = self._sub_fmt_var.get()
        tmp_dir = tempfile.mkdtemp(prefix="cf_subs_")
        tmp_base = os.path.join(tmp_dir, "sub")

        from core import network as _net

        cmd = yto.subtitles_only_argv(
            ytdlp,
            url,
            lang,
            sub_fmt,
            tmp_base,
            playlist=self._playlist_var.get(),
            auto=self._sub_auto_var.get(),
        )
        try:
            _proc.run(cmd, timeout=30, text=False, env=_net.subprocess_env())
        except (ProcessError, OSError):
            logger.debug("_download_sub_for_burn: best-effort step failed", exc_info=True)
        # Find the downloaded sub file
        for fname in os.listdir(tmp_dir):
            if fname.startswith("sub") and fname.endswith(("." + sub_fmt, ".srt", ".vtt", ".ass")):
                return os.path.join(tmp_dir, fname)
        return ""

    def _run_ffmpeg_encode(self, cmd: list[str], tmp: str, out: str) -> None:
        total_dur = self._video_info.get("duration", 0) or 0

        def _worker(progress_cb: Callable[[str], None], cancel_fn: Callable[[], bool]) -> int:
            try:
                proc = _proc.spawn(
                    cmd, stdout=_proc.PIPE, stderr=_proc.STDOUT, text=True, bufsize=1
                )
                self._active_proc = proc
                for line in _proc.lines(proc):
                    if cancel_fn():
                        proc.terminate()
                        self._active_proc = None
                        return -1
                    stripped = line.rstrip()
                    if not stripped:
                        continue
                    m = FFMPEG_TIME_RE.search(stripped)
                    if m and total_dur > 0:
                        elapsed = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
                        pct = min(100.0, (elapsed / total_dur) * 100)
                        self.after(0, partial(self._on_encode_progress, pct, elapsed, total_dur))
                    else:
                        progress_cb(stripped)
                rc = proc.returncode
            except (OSError, ProcessError) as exc:
                logger.debug("_worker: best-effort step failed", exc_info=True)
                self.after(
                    0, partial(self.log_tagged, self.console, f"⚠ Encode error: {exc}", "error")
                )
                rc = 1
            finally:
                self._active_proc = None
            return rc

        def _on_done(task_id: str, rc: int) -> None:
            with contextlib.suppress(OSError):
                os.remove(tmp)
            self.after(0, partial(self._on_single_done, rc, out))

        self.enqueue_render(
            f"YT Encode: {os.path.basename(out)}",
            output_path=out,
            work=_worker,
            hooks=Hooks(
                on_progress=lambda tid, line: self.after(0, partial(self.log, self.console, line)),
                on_complete=_on_done,
            ),
        )

    def _on_encode_progress(self, pct: float, elapsed: float, total: float) -> None:
        self._progress["value"] = pct
        remaining = max(0, total - elapsed)
        h, r = divmod(int(remaining), 3600)
        m, s = divmod(r, 60)
        self._prog_status_var.set(f"Encoding {pct:.1f}%  ETA {h:02d}:{m:02d}:{s:02d}")

    def _on_single_done(self, rc: int, out_path: str) -> None:
        self._reset_download_ui()
        if rc == 0:
            self._progress["value"] = 100
            self._prog_status_var.set("✔ Complete!")
            self.log_tagged(self.console, t("youtube.saved_out_path", out_path=out_path), "success")
            title = self._title_var.get()
            duration = self._dur_var.get()
            url = self._url_var.get().strip()
            self._append_history(title, duration, url, out_path)
            self.show_result(0, out_path)
        else:
            self._prog_status_var.set(f"✘ Error (code {rc})")
            self.log_tagged(self.console, t("youtube.failed_code_rc", rc=rc), "error")
