"""gui/pages/social/youtube/page.py - Video Downloader & Media Extractor

A front end for the third-party yt-dlp tool: real-time progress, audio
extraction, SponsorBlock, chapter-aware trimming, a batch / playlist queue,
subtitles, live stream recording, sign-in and bot checks, cookies, the download
history, format filtering and complete FFmpeg encode settings.

yt-dlp is independent open-source software; FFmpeg Workbench only launches it
(the notice on the page says so).  The page is made of parts, one file each,
that own their settings and talk through what they're given: the link row and
live tools (link.py), the video's facts (facts.py), the settings (settings.py,
with its pages in quality.py, pages.py and login.py), the time range
(time_range.py), where it's saved and one download's run (download.py), yt-dlp
itself and the progress bar (runner.py), the batch queue (batch.py) and the
history (history.py).  The settings are read into one core.ops.youtube.Request.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from functools import partial
from typing import Any

from PySide6.QtCore import Property, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication

from core import proc as _proc
from core import tasks, ui
from core import ytdlp as ytdlp_core
from core.errors import ToolError
from core.i18n import t, t_or
from core.ops import youtube as yto
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.page import Page
from gui.pages.social.youtube.batch import BatchQueue
from gui.pages.social.youtube.download import Downloads, SaveTo
from gui.pages.social.youtube.facts import VideoFacts
from gui.pages.social.youtube.history import History
from gui.pages.social.youtube.link import LinkRow, LiveTools
from gui.pages.social.youtube.runner import ProgressRow, Runner
from gui.pages.social.youtube.settings import DownloadSettings
from gui.pages.social.youtube.shared import AUDIO_TYPES, VIDEO_TYPES, fmt_dur
from gui.pages.social.youtube.time_range import TimeRange

logger = logging.getLogger("crossfader.social.youtube")


class DownloaderPage(Page):
    """The Video Downloader page: every part together, plus what the app asks of a page."""

    TOOL = ToolId.VIDEO_DOWNLOADER
    accepted_kinds = ("text",)
    routeChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.video_info: dict[str, Any] = {}
        self._start_after_fetch = False  # a link from the Start page: download once fetched
        self._direct = False
        self._route_timer = QTimer(self)
        self._route_timer.setInterval(1500)
        self._route_timer.timeout.connect(self._poll_route)
        # the order matters: a part reached from two places is saved under the first
        self.live = LiveTools(self, self._say)
        self.link = LinkRow()
        self.live.attach(self.link)
        self.facts = VideoFacts(self._say)
        self.settings = DownloadSettings(retype=self._retype)
        self.time_range = TimeRange()
        self.save_to = SaveTo()
        self.progress = ProgressRow()
        self.runner = Runner(self._say, self.progress)
        self.downloads = Downloads(self, runner=self.runner, progress=self.progress, say=self._say)
        self.batch = BatchQueue(
            runner=self.runner,
            progress=self.progress,
            say=self._say,
            remember=self._remember,
            argv=self.settings.batch_argv,
        )
        self.history = History()
        self.main_action = self.start_download
        ui.after(200, self._check_ytdlp)

    def _say(self, msg: str, tag: str = "") -> None:
        """A line in the log (from any thread); *tag* colours it."""
        self.log_line(msg, tag)

    def _g_direct(self) -> bool:
        return self._direct

    direct = Property(bool, _g_direct, notify=routeChanged)  # type: ignore[assignment]

    def _poll_route(self) -> None:
        """Tails: a clear warning while downloads bypass Tor (Settings → Network)."""
        try:
            from core import tails

            on = tails.direct_enabled()
        except (ImportError, OSError):
            logger.debug("_poll_route: best-effort step failed", exc_info=True)
            on = False
        if on != self._direct:
            self._direct = on
            self.routeChanged.emit()

    def on_show(self) -> None:
        """While the page shows, the route is watched (Settings → Network can change it)."""
        self._poll_route()
        self._route_timer.start()

    def on_hide(self) -> None:
        self._route_timer.stop()
        super().on_hide()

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
        setter = getattr(self.shell(), "set_ytdlp_status", None)  # the status bar (and updates)
        if callable(setter):
            setter(version, path)

    def _remember(self, title: str, duration: str, url: str, path: str) -> None:
        self.history.add(title, duration, url, path)

    def _retype(self, code: str) -> None:
        self.save_to.retype(code)

    # ── what the app asks of a page ──────────────────────────────────
    def on_app_closing(self) -> None:
        """The app is quitting: stop a live-stream recording (the file is kept)."""
        self._route_timer.stop()
        self.live.stop()

    def load_file(self, path: str) -> bool:
        """A cookies.txt dropped on the page becomes the login; nothing else is taken."""
        if not self.settings.login.use_cookies_file(path):
            return False
        self.settings.show_tab("login")
        name = os.path.basename(path)
        self._say(t_or("youtube.login.using", "Using the login in {name}").format(name=name))
        return True

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py)."""
        return {
            "paste_fetch": self.paste_and_fetch,
            "batch": self.toggle_batch,
            "history": self.history.toggle,
        }

    @Slot()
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

    @Slot()
    def paste_and_fetch(self) -> None:
        """Ctrl+Shift+V: the link on the clipboard into the box, then fetch it."""
        board = QGuiApplication.clipboard()
        text = board.text().strip() if board is not None else ""
        if text:
            self.link.url.set(text)
            self.fetch()

    @Slot()
    def pasted(self) -> None:
        """A paste into the link box: a link is fetched straight away."""
        ui.after(200, self._fetch_if_link)

    def _fetch_if_link(self) -> None:
        if yto.site_link(self.link.url.get()):
            self.fetch()

    # ── reading a link ───────────────────────────────────────────────
    @Slot()
    def fetch(self) -> None:
        url = self.link.link()
        if not url:
            dialogs.showwarning(t("common.warning"), t("youtube.paste_a_video_url_first"))
            return
        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            dialogs.showerror(
                t("common.error"), t("youtube.yt_dlp_is_required_install_pip_install")
            )
            return
        self.link.set_state(fetching=True)
        self._say(t("youtube.fetching_info_url", url=url))
        tasks.submit(
            partial(ytdlp_core.fetch_info, ytdlp, url, playlist=bool(self.link.playlist.get())),
            on_done=self._fetched,
            on_error=self._fetch_failed,
            name="yt-dlp info",
        )

    def _fetched(self, info: dict[str, Any]) -> None:
        self.link.set_state(fetching=False)
        self.show_info(info)
        if self._start_after_fetch:
            self._start_after_fetch = False
            self.start_download()

    def _fetch_failed(self, exc: BaseException) -> None:
        self.link.set_state(fetching=False)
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
        self.link.set_state(live=live)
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

    # ── downloading ──────────────────────────────────────────────────
    def _where_to(self) -> str:
        """The file to save to: the box's, or one asked for; "Save as" follows
        a typed extension ("song.mp3" means sound only, whatever was chosen)."""
        out = self.save_to.var.get().strip()
        if not out:
            ext = self.settings.save_as_code()
            out = dialogs.ask_save("", kind="any", defaultextension="." + ext)
        if out:
            self.save_to.var.set(out)
            typed = os.path.splitext(out)[1].lower().lstrip(".")
            if typed in VIDEO_TYPES + AUDIO_TYPES and typed != self.settings.save_as_code():
                self.settings.set_save_as(typed)
        return out

    def _ready(self) -> tuple[str, str, str, yto.Request] | None:
        """(yt-dlp, link, file, request) for a download; None, said why, when it can't start."""
        url = self.link.link()
        if not url:
            dialogs.showwarning(t("common.warning"), t("youtube.paste_a_video_url_first"))
            return None
        out = self._where_to()
        if not out:
            return None
        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            dialogs.showerror(t("common.error"), t("youtube.install_pip_install_yt_dlp_or_place"))
            return None
        try:
            section = self.time_range.span()
            request = self.settings.request(
                playlist=bool(self.link.playlist.get()), section=section
            )
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return None
        try:
            yto.check_route(ytdlp, url)  # offline? strict proxy not set up? say so now
        except OSError as exc:
            from core import network as _net

            dialogs.showwarning(t("common.warning"), _net.explain_error(exc))
            return None
        return ytdlp, url, out, request

    @Slot()
    def start_download(self) -> None:
        if self.downloads.busy():
            return
        ready = self._ready()
        if ready is None:
            return
        ytdlp, url, out, request = ready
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

    @Slot()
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
