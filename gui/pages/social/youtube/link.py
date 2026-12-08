"""gui/pages/social/youtube/link.py - the link row (the link, Playlist, Fetch info,
Preview, Browser, Record) and what Preview, Browser and Record do."""

from __future__ import annotations

import logging
import os
import time
import webbrowser
from datetime import datetime

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import proc as _proc
from core import tasks, ui
from core import ytdlp as ytdlp_core
from core.errors import ProcessError
from core.i18n import t
from core.ops import youtube as yto
from gui.bridge import tidy
from gui.kit import dialogs
from gui.kit.var import BooleanVar, StringVar
from gui.pages.social.youtube.shared import Say

logger = logging.getLogger("crossfader.social.youtube")


class LinkRow(QObject):
    """The link box and the state of the buttons beside it."""

    page_part = True
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.url = StringVar()
        self.playlist = BooleanVar(False)
        self.fetching = False
        self.loading_preview = False
        self.recording = False
        self.live = False  # the link fetched is a live stream: it can be recorded

    def link(self) -> str:
        return self.url.get().strip()

    def _g_url(self) -> QObject:
        return self.url

    def _g_playlist(self) -> QObject:
        return self.playlist

    def _g_fetch(self) -> str:
        return tidy(t("youtube.fetching") if self.fetching else t("youtube.fetch_info"))

    def _g_preview(self) -> str:
        return tidy(t("youtube.loading") if self.loading_preview else t("youtube.preview"))

    def _g_record(self) -> str:
        return tidy(t("youtube.recording") if self.recording else t("youtube.record"))

    def _g_states(self) -> dict[str, bool]:
        return {
            "fetch": not self.fetching,
            "preview": not self.loading_preview,
            "record": self.live and not self.recording,
        }

    urlVar = Property(QObject, _g_url, constant=True)  # type: ignore[assignment]
    playlistVar = Property(QObject, _g_playlist, constant=True)  # type: ignore[assignment]
    fetchText = Property(str, _g_fetch, notify=changed)  # type: ignore[assignment]
    previewText = Property(str, _g_preview, notify=changed)  # type: ignore[assignment]
    recordText = Property(str, _g_record, notify=changed)  # type: ignore[assignment]
    usable = Property("QVariantMap", _g_states, notify=changed)  # type: ignore[assignment]

    def set_state(self, **states: bool) -> None:
        for name, on in states.items():
            setattr(self, name, on)
        self.changed.emit()


class LiveTools(QObject):
    """Preview (the stream in the player), Browser, and recording a live stream."""

    page_part = True

    def __init__(self, page: QObject, say: Say) -> None:
        super().__init__()
        self._page = page
        self._say = say
        self.record_proc: _proc.Popen[str] | None = None
        self._record_start = 0.0
        self._row: LinkRow | None = None

    def attach(self, row: LinkRow) -> None:
        self._row = row

    @property
    def links(self) -> LinkRow:
        if self._row is None:
            raise RuntimeError("the link row is made first")
        return self._row

    @Slot()
    def open_browser(self) -> None:
        url = self.links.link()
        if url:
            webbrowser.open(url)

    @Slot()
    def preview(self) -> None:
        url = self.links.link()
        if not url:
            dialogs.showwarning(t("common.warning"), t("youtube.paste_a_video_url_first"))
            return
        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            self.open_browser()
            return
        self.links.set_state(loading_preview=True)
        self._say(t("log.youtube.resolving_stream_for_preview"), "")
        playlist = bool(self.links.playlist.get())
        tasks.submit(lambda: self._preview_work(ytdlp, url, playlist=playlist))

    def _preview_work(self, ytdlp: str, url: str, *, playlist: bool) -> None:
        """Worker thread: the stream's own address, played."""
        try:
            from core import network as _net

            route = _net.tool_proxy(url)
            if route and route.startswith("socks"):
                self._say(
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
                self._say(t("youtube.could_not_resolve_stream_url_for_preview"), "error")
                return
            proc = _proc.spawn(yto.stream_preview_cmd(lines[0]), env=_net.subprocess_env())
            ui.call_soon(setattr, self._page, "preview_proc", proc)
            self._say(t("youtube.playing_in_ffplay"), "info")
        except Exception as exc:  # the preview reports whatever stopped it in its log
            logger.debug("_preview_work: best-effort step failed", exc_info=True)
            self._say(f"⚠ Preview error: {exc}", "error")
        finally:
            ui.call_soon(self.links.set_state, loading_preview=False)

    @Slot()
    def record(self) -> None:
        url = self.links.link()
        if not url:
            dialogs.showwarning(t("common.warning"), t("youtube.paste_a_live_stream_url_first"))
            return
        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            dialogs.showerror(t("common.error"), t("youtube.install_yt_dlp_first"))
            return
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        template = os.path.join(os.path.expanduser("~"), "Downloads", f"recording_{ts}.%(ext)s")
        from core import network as _net

        try:
            cmd = yto.live_record_argv(ytdlp, url, template)
        except OSError as exc:
            dialogs.showwarning(t("common.warning"), _net.explain_error(exc))
            return
        self._say(t("youtube.starting_live_recording_out_template", out_template=template), "")
        self.links.set_state(recording=True)
        self._record_start = time.time()
        tasks.start_service(lambda: self._record_work(cmd), name="worker")

    def _record_work(self, cmd: list[str]) -> None:
        """Worker thread: yt-dlp records until the stream ends or is stopped."""
        from core import network as _net

        try:
            self.record_proc = _proc.spawn(
                cmd,
                stdout=_proc.PIPE,
                stderr=_proc.STDOUT,
                text=True,
                bufsize=1,
                env=_net.subprocess_env(),
            )
            for line in _proc.lines(self.record_proc):
                stripped = line.rstrip()
                if stripped:
                    h, r = divmod(int(time.time() - self._record_start), 3600)
                    m, s = divmod(r, 60)
                    self._say(f"[{h:02d}:{m:02d}:{s:02d}] {stripped}", "")
        except (OSError, ProcessError) as exc:
            logger.debug("_record_work: best-effort step failed", exc_info=True)
            self._say(f"⚠ Record error: {exc}", "error")
        finally:
            ui.call_soon(self.links.set_state, recording=False)
            self.record_proc = None

    def stop(self) -> None:
        """The app is quitting: stop a recording (the file is kept)."""
        _proc.kill_tree(self.record_proc)
