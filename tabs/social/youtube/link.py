"""Video Downloader: the link row (the link, Playlist, Fetch info, Preview,
Browser, Record) and what Preview, Browser and Record do."""

from __future__ import annotations

import logging
import os
import time
import tkinter as tk
import webbrowser
from collections.abc import Callable
from datetime import datetime
from tkinter import messagebox

from core import proc as _proc
from core import tasks
from core import ytdlp as ytdlp_core
from core.errors import ProcessError
from core.i18n import t
from core.ops import youtube as yto
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.social.youtube.runner import Say

logger = logging.getLogger("crossfader.social.youtube")


class LinkRow:
    """The link box and the buttons beside it; *on_fetch* and *on_paste* are the page's."""

    def __init__(
        self,
        root: tk.Misc,
        *,
        on_fetch: Callable[[], object],
        on_paste: Callable[[], object],
        live: LiveTools,
    ) -> None:
        row = tk.Frame(root, bg=CLR["bg"])
        row.pack(fill="x", padx=px(20), pady=px(14, 8))
        tk.Label(
            row, text=t("youtube.url"), font=(UI_FONT, 10, "bold"), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left")
        self.url = tk.StringVar()
        self.entry = tk.Entry(
            row,
            textvariable=self.url,
            width=52,
            relief="flat",
            font=(UI_FONT, 10),
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
            highlightthickness=px(1),
            highlightbackground=CLR["border"],
            highlightcolor=CLR["accent"],
        )
        self.entry.pack(side="left", padx=px(8))
        self.entry.bind("<<Paste>>", lambda _e: on_paste())
        self.playlist = tk.BooleanVar(value=False)
        tk.Checkbutton(
            row,
            text=t("youtube.playlist"),
            variable=self.playlist,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
            cursor="hand2",
        ).pack(side="left", padx=px(0, 8))
        self.btn_fetch = self._button(row, t("youtube.fetch_info"), on_fetch)
        self.btn_preview = self._button(row, t("youtube.preview"), live.preview, CLR["accent"])
        self._button(row, t("youtube.browser"), live.open_browser)
        self.btn_record = tk.Button(
            row,
            text=t("youtube.record"),
            relief="flat",
            font=(UI_FONT, 9),
            cursor="hand2",
            bg=CLR["red"],
            fg="white",
            activebackground=CLR["pink"],
            activeforeground="white",
            padx=px(8),
            pady=px(3),
            state="disabled",
            command=live.record,
        )
        self.btn_record.pack(side="left", padx=px(0, 5))
        live.attach(self)

    @staticmethod
    def _button(
        row: tk.Misc, text: str, cmd: Callable[[], object], bg: str | None = None
    ) -> tk.Button:
        b = tk.Button(
            row,
            text=text,
            relief="flat",
            font=(UI_FONT, 9),
            cursor="hand2",
            bg=bg or CLR["panel"],
            fg=CLR["fg"] if not bg else "white",
            activebackground=CLR["accent"],
            activeforeground="white",
            padx=px(8),
            pady=px(3),
            command=cmd,
        )
        b.pack(side="left", padx=px(0, 5))
        return b

    def link(self) -> str:
        return self.url.get().strip()


class LiveTools:
    """Preview (the stream in the player), Browser, and recording a live stream."""

    def __init__(self, page: BaseTab, say: Say) -> None:
        self._page = page
        self._say = say
        self.record_proc: _proc.Popen[str] | None = None
        self._record_start = 0.0
        self._row: LinkRow | None = None

    def attach(self, row: LinkRow) -> None:
        self._row = row

    @property
    def links(self) -> LinkRow:
        assert self._row is not None, "the link row is made first"
        return self._row

    def open_browser(self) -> None:
        url = self.links.link()
        if url:
            webbrowser.open(url)

    def preview(self) -> None:
        url = self.links.link()
        if not url:
            messagebox.showwarning(t("common.warning"), t("youtube.paste_a_video_url_first"))
            return
        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            self.open_browser()
            return
        self.links.btn_preview.config(state="disabled", text=t("youtube.loading"))
        self._say(t("log.youtube.resolving_stream_for_preview"), "")
        tasks.submit(lambda: self._preview_work(ytdlp, url, playlist=self.links.playlist.get()))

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
            self._page.preview_proc = _proc.spawn(
                yto.stream_preview_cmd(lines[0]), env=_net.subprocess_env()
            )
            self._say(t("youtube.playing_in_ffplay"), "info")
        except Exception as exc:  # the preview reports whatever stopped it in its log
            logger.debug("_preview_work: best-effort step failed", exc_info=True)
            self._say(f"⚠ Preview error: {exc}", "error")
        finally:
            self._page.after(
                0, lambda: self.links.btn_preview.config(state="normal", text=t("youtube.preview"))
            )

    def record(self) -> None:
        url = self.links.link()
        if not url:
            messagebox.showwarning(t("common.warning"), t("youtube.paste_a_live_stream_url_first"))
            return
        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            messagebox.showerror(t("common.error"), t("youtube.install_yt_dlp_first"))
            return
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        template = os.path.join(os.path.expanduser("~"), "Downloads", f"recording_{ts}.%(ext)s")
        from core import network as _net

        try:
            cmd = yto.live_record_argv(ytdlp, url, template)
        except OSError as exc:
            messagebox.showwarning(t("common.warning"), _net.explain_error(exc), parent=self._page)
            return
        self._say(t("youtube.starting_live_recording_out_template", out_template=template), "")
        self.links.btn_record.config(state="disabled", text=t("youtube.recording"))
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
            self._page.after(
                0, lambda: self.links.btn_record.config(state="normal", text=t("youtube.record"))
            )
            self.record_proc = None

    def stop(self) -> None:
        """The app is quitting: stop a recording (the file is kept)."""
        _proc.kill_tree(self.record_proc)
