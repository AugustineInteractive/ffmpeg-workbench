"""Video Downloader: the page - its parts (one file each) built in order and
joined up: a fetched link fills the facts, the qualities and the chapters; the
settings are read into one request when Download is pressed."""

from __future__ import annotations

import logging
import os
import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import messagebox
from typing import Any

from core import proc as _proc
from core import tasks
from core import ytdlp as ytdlp_core
from core.errors import ToolError
from core.i18n import t, t_or
from core.ops import youtube as yto
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.kit import dialogs
from tabs.kit.tktyped import show_tab
from tabs.social.youtube.batch import BatchQueue
from tabs.social.youtube.download import Downloads, SaveTo
from tabs.social.youtube.facts import VideoFacts
from tabs.social.youtube.history import History
from tabs.social.youtube.link import LinkRow, LiveTools
from tabs.social.youtube.runner import ProgressRow, Runner
from tabs.social.youtube.settings import DownloadSettings
from tabs.social.youtube.shared import AUDIO_TYPES, VIDEO_TYPES, fmt_dur
from tabs.social.youtube.time_range import TimeRange
from tabs.widgets import scroll_body

logger = logging.getLogger("crossfader.social.youtube")


class YouTubeDownloaderTab(BaseTab):
    """The Video Downloader page: every part together, plus what the app asks of a page."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.video_info: dict[str, Any] = {}
        self._start_after_fetch = False  # a link from the Start page: download once fetched
        self._build_ui()
        self.after(200, self._check_ytdlp)

    def _say(self, msg: str, tag: str = "") -> None:
        """A line in the log (from any thread); *tag* colours it."""
        if tag:
            self.log_tagged(self.console, msg, tag)
        else:
            self.log(self.console, msg)

    def _build_ui(self) -> None:
        # Tails: a clear warning while downloads bypass Tor (Settings → Network)
        self.route_banner = tk.Label(
            self,
            text=t("youtube.direct_connection_not_anonymous_downloads_are_by"),
            bg="#B71C1C",
            fg="white",
            font=(UI_FONT, 10, "bold"),
            pady=px(6),
        )
        self._poll_route_banner()
        root = scroll_body(self)
        self.make_header(root, t("tab.youtube_downloader"), t("youtube.tab_description"), icon="▶")
        self._build_disclaimer(root)
        self.live = LiveTools(self, self._say)
        self.link = LinkRow(root, on_fetch=self.fetch, on_paste=self._pasted, live=self.live)
        self.facts = VideoFacts(root, self._say)
        self.settings = DownloadSettings(root, retype=self._retype)
        self.time_range = TimeRange(root)
        self.save_to = SaveTo(root)
        self.progress = ProgressRow(root)
        self.runner = Runner(self, self._say, self.progress)
        self.downloads = Downloads(
            root,
            self,
            runner=self.runner,
            progress=self.progress,
            say=self._say,
            on_download=self.start_download,
            on_cancel=self.cancel,
            on_batch=self.toggle_batch,
        )
        self.batch = BatchQueue(
            root,
            runner=self.runner,
            progress=self.progress,
            say=self._say,
            remember=self._remember,
            argv=self.settings.batch_argv,
        )
        self.console = self.make_console_block(
            root, height=5, bg=CLR["bg"], padx=px(20), pady=px(0, 6)
        )
        self.history = History(root)

    def _build_disclaimer(self, root: tk.Frame) -> None:
        """The always-visible legal notice: FFmpeg Workbench is not the third-party
        yt-dlp tool or the sites it reaches, and copyright stays the person's
        responsibility.  Translated like the rest of the app, but each translation
        ends by saying the English text is the authoritative one: legal language
        can shift meaning when translated."""
        outer = tk.Frame(
            root, bg=CLR["bg"], highlightthickness=px(1), highlightbackground=CLR["orange"]
        )
        outer.pack(fill="x", padx=px(20), pady=px(10, 4))
        inner = tk.Frame(outer, bg=CLR["bg"])
        inner.pack(fill="x", padx=px(12), pady=px(8))
        tk.Label(
            inner,
            text=t("youtube.important_notice_third_party_tool_user_responsib"),
            font=(UI_FONT, 10, "bold"),
            bg=CLR["bg"],
            fg=CLR["orange"],
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            inner,
            text=t("youtube.disclaimer_body"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            anchor="w",
            justify="left",
            wraplength=px(900),
        ).pack(fill="x", pady=px(4, 0))

    def _poll_route_banner(self) -> None:
        try:
            from core import tails

            on = tails.direct_enabled()
        except (ImportError, OSError):
            logger.debug("_poll_route_banner: best-effort step failed", exc_info=True)
            on = False
        try:
            if on and not self.route_banner.winfo_ismapped():
                self.route_banner.pack(fill="x")
            elif not on and self.route_banner.winfo_ismapped():
                self.route_banner.pack_forget()
            self.after(1500, self._poll_route_banner)
        except tk.TclError:
            pass

    def _check_ytdlp(self) -> None:
        p = ytdlp_core.ytdlp_path()
        if not p:
            self._say(t("youtube.yt_dlp_not_found_options_pip_install"), "warn")
            return
        tasks.submit(
            partial(ytdlp_core.version, p),
            on_done=partial(self._ytdlp_found, p),
            on_error=lambda _e: self._say(t("youtube.yt_dlp_found"), "success"),
            name="yt-dlp version",
        )

    def _ytdlp_found(self, path: str, version: str) -> None:
        self._say(t("youtube.yt_dlp_found_v_version", version=version), "success")
        setter = getattr(self.winfo_toplevel(), "set_ytdlp_status", None)  # the status bar
        if setter is not None:
            setter(version, path)

    def _remember(self, title: str, duration: str, url: str, path: str) -> None:
        self.history.add(title, duration, url, path)  # made last, below the log

    def _retype(self, code: str) -> None:
        self.save_to.retype(code)

    # ── What the app asks of a page ──────────────────────────────────
    def on_app_closing(self) -> None:
        """The app is quitting: stop a live-stream recording (the file is kept)."""
        self.live.stop()

    def load_file(self, path: str) -> bool:
        """A cookies.txt dropped on the page becomes the login; nothing else is taken."""
        if not self.settings.login.use_cookies_file(path):
            return False
        show_tab(self.settings.nb, str(self.settings.tab_login))
        name = os.path.basename(path)
        self._say(t_or("youtube.login.using", "Using the login in {name}").format(name=name))
        return True

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py; tabs/kit/contracts.py HasHotkeys)."""
        return {
            "paste_fetch": self.paste_and_fetch,
            "batch": self.toggle_batch,
            "history": self.history.toggle,
        }

    def toggle_batch(self) -> None:
        self.batch.toggle()

    def take_link(self, url: str) -> None:
        """A link pasted elsewhere (the Start page): fetch it and, when it is
        one video, download it with the current settings straight away."""
        if self.downloads.busy():
            self.batch.queue(url)
            self._say(t("youtube.a_download_is_running_so_url_was", url=url), "warn")
            return
        self.link.url.set(url)
        self._start_after_fetch = yto.is_one_video(url)
        if not self._start_after_fetch:
            self._say(t("youtube.this_link_has_several_videos_choose_then"))
        self.fetch()

    def paste_and_fetch(self) -> None:
        """Ctrl+Shift+V: the link on the clipboard into the box, then fetch it."""
        try:
            text = str(self.clipboard_get()).strip()
        except tk.TclError:
            return
        if text:
            self.link.url.set(text)
            self.fetch()

    def _pasted(self) -> None:
        self.after(200, self._fetch_if_link)

    def _fetch_if_link(self) -> None:
        if yto.site_link(self.link.url.get()):
            self.fetch()

    # ── Reading a link ───────────────────────────────────────────────
    def fetch(self) -> None:
        url = self.link.link()
        if not url:
            messagebox.showwarning(t("common.warning"), t("youtube.paste_a_video_url_first"))
            return
        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            messagebox.showerror(
                t("common.error"), t("youtube.yt_dlp_is_required_install_pip_install")
            )
            return
        self.link.btn_fetch.config(state="disabled", text=t("youtube.fetching"))
        self._say(t("youtube.fetching_info_url", url=url))
        tasks.submit(
            partial(ytdlp_core.fetch_info, ytdlp, url, playlist=bool(self.link.playlist.get())),
            on_done=self._fetched,
            on_error=self._fetch_failed,
            name="yt-dlp info",
        )

    def _fetched(self, info: dict[str, Any]) -> None:
        self.link.btn_fetch.config(state="normal", text=t("youtube.fetch_info"))
        self.show_info(info)
        if self._start_after_fetch:
            self._start_after_fetch = False
            self.start_download()

    def _fetch_failed(self, exc: BaseException) -> None:
        self.link.btn_fetch.config(state="normal", text=t("youtube.fetch_info"))
        self._start_after_fetch = False
        if isinstance(exc, _proc.ProcessTimeout):
            msg = "⚠ Timed out fetching video info."
        elif isinstance(exc, ToolError):
            msg = f"⚠ {exc}"
        else:
            msg = f"⚠ Fetch error: {exc}"
        self._say(msg, "error")

    def show_info(self, info: dict[str, Any]) -> None:
        """A fetched video: its facts, qualities, chapters and subtitle languages,
        video or sound, a name to save it under, its length and thumbnail."""
        self.video_info = info
        live = self.facts.show(info)
        self.link.btn_record.config(state="normal" if live else "disabled")
        if live:
            self._say(t("youtube.live_stream_detected"), "warn")
        self.settings.show_video(info)
        self.time_range.show_chapters(info.get("chapters") or [])
        self.settings.follow_picture(info)
        title = self.facts.title.get()
        self.save_to.suggest(
            title, self.settings.save_as_code(), playlist=bool(self.link.playlist.get())
        )
        dur = info.get("duration") or 0
        if dur:
            self.time_range.set_length(dur)
        if info.get("thumbnail"):
            self.facts.fetch_thumbnail(info["thumbnail"])
        self._say(f"✔ {title}  [{fmt_dur(dur)}]", "success")

    # ── Downloading ──────────────────────────────────────────────────
    def _where_to(self) -> str:
        """The file to save to: the box's, or one asked for; "Save as" follows
        a typed extension ("song.mp3" means sound only, whatever was chosen)."""
        out = self.save_to.var.get().strip()
        if not out:
            ext = self.settings.save_as_code()
            out = dialogs.asksaveasfilename(
                defaultextension="." + ext,
                filetypes=[(ext.upper(), f"*.{ext}"), (t("youtube.all_files"), t("ducker.item_2"))],
            )
        if out:
            self.save_to.var.set(out)
            typed = os.path.splitext(out)[1].lower().lstrip(".")
            if typed in VIDEO_TYPES + AUDIO_TYPES and typed != self.settings.save_as_code():
                self.settings.set_save_as(typed)
        return out

    def start_download(self) -> None:
        url = self.link.link()
        if not url:
            messagebox.showwarning(t("common.warning"), t("youtube.paste_a_video_url_first"))
            return
        out = self._where_to()
        if not out:
            return
        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            messagebox.showerror(
                t("common.error"), t("youtube.install_pip_install_yt_dlp_or_place")
            )
            return
        try:
            section = self.time_range.span()
            request = self.settings.request(
                playlist=bool(self.link.playlist.get()), section=section
            )
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc))
            return
        try:
            yto.check_route(ytdlp, url)  # offline? strict proxy not set up? say so now
        except OSError as exc:
            from core import network as _net

            messagebox.showwarning(t("common.warning"), _net.explain_error(exc), parent=self)
            return
        self.downloads.started()
        saved = self.downloads.run(
            ytdlp,
            url,
            request,
            out,
            finished=self._finished,
            duration=self.video_info.get("duration", 0) or 0,
        )
        if saved != out:  # sound only: the box shows the file it becomes
            self.save_to.set_suggested(saved)

    def _finished(self, rc: int, path: str) -> None:
        self.downloads.finished(rc, path, self.facts, self.link.link(), self.history)

    def cancel(self) -> None:
        """Stop the download (and the batch): yt-dlp's own FFmpeg and aria2c too."""
        self.runner.cancel_requested = True  # also stops fresh-circuit retries
        try:
            self.runner.stop()
        except OSError as exc:
            logger.debug("cancel: best-effort step failed", exc_info=True)
            self._say(t("youtube.cancel_error_exc", exc=exc), "warn")
        self.batch.running = False
        self._say(t("youtube.download_cancelled"), "warn")
        self.downloads.reset()
