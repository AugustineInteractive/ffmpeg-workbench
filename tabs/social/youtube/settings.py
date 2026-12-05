"""Video Downloader: the settings notebook - its pages (pages.py, quality.py) kept
in step with one "Save as" choice, and read into one plain request."""

from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import ttk
from typing import Any

from core.i18n import t, t_or
from core.ops import youtube as yto
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.tktyped import hide_tab, on_write
from tabs.kit.youtube_login import LoginPanel
from tabs.social.youtube.pages import (
    AudioPage,
    EncodePage,
    NetworkPage,
    SponsorPage,
    SubsPage,
    ytdlp_options,
)
from tabs.social.youtube.playlists import PlaylistPage
from tabs.social.youtube.quality import QualityPage
from tabs.social.youtube.shared import AUDIO_TYPES, SAVE_AS

logger = logging.getLogger("crossfader.social.youtube")


class DownloadSettings:
    """The notebook under the video's facts.  Sound only or video is one choice -
    made in "Save as", the Download Mode, the filter, the Encode page's container
    or the Audio page - and the rest follows; *retype* gives the file to save the
    new extension."""

    def __init__(self, root: tk.Misc, retype: Callable[[str], object]) -> None:
        self._retype = retype
        self._syncing = False
        self.auto_audio = False  # sound only was chosen by the app, for a link with no picture
        holder = tk.Frame(root, bg=CLR["bg"])
        holder.pack(fill="x", padx=px(20), pady=px(0, 8))
        style = ttk.Style()
        try:
            style.configure("YT.TNotebook", background=CLR["bg"])
            style.configure("YT.TNotebook.Tab", font=(UI_FONT, 9), padding=px(8, 4))
        except tk.TclError:
            logger.debug("DownloadSettings: best-effort step failed", exc_info=True)
        self.nb = ttk.Notebook(holder)
        self.nb.pack(fill="x")
        self.quality = QualityPage(
            self._page(t("youtube.quality")),
            sound=self._sound_format,
            on_save_as=lambda: self.set_save_as(self.save_as_code()),
            on_filter=self.filter_clicked,
            on_mode=self.mode_clicked,
        )
        self.tab_quality = self._last
        self.encode = EncodePage(self._page(t("youtube.encode")))
        self.tab_encode = self._last
        self.audio = AudioPage(self._page(t("youtube.audio_only")))
        self.tab_audio = self._last
        self.subs = SubsPage(self._page(t("youtube.subs_meta")))
        self.tab_subs = self._last
        self.sponsor = SponsorPage(self._page(t("youtube.sponsorblock")))
        self.playlists = PlaylistPage(self._page(t("downloader.playlists")))
        self.network = NetworkPage(self._page(t("youtube.network_advanced")))
        # PO tokens and the person's own login (saved; every yt-dlp run uses them)
        self.tab_login = self._page(t_or("youtube.login.tab", "Sign-in & bot checks"))
        self.login = LoginPanel(self.tab_login)
        self.login.pack(fill="x")
        self._follow_choices()

    def _page(self, title: str) -> tk.Frame:
        self._last = tk.Frame(self.nb, bg=CLR["bg"], padx=px(10), pady=px(8))
        self.nb.add(self._last, text=title)
        return self._last

    def _follow_choices(self) -> None:
        """Keep the pages in step with what is chosen."""
        # a format picked on the Encode or Audio page becomes "Save as" too
        on_write(self.encode.container, partial(self._picked_elsewhere, self.encode.container))
        on_write(self.audio.format, partial(self._picked_elsewhere, self.audio.format))
        on_write(self.quality.mode, self.show_mode_pages)
        self.show_mode_pages()
        self.quality.show_note()

    def show_mode_pages(self) -> None:
        """Only what applies to the download mode shows: the Encode page when
        re-encoding, the Audio Only page for sound only, the subtitle options when
        there is a picture (burning them in only when re-encoding)."""
        mode = self.quality.mode.get()
        for page, wanted in (
            (self.tab_encode, mode == "encode"),
            (self.tab_audio, mode == "audio"),
        ):
            if wanted:
                self.nb.add(page)  # a hidden page comes back in its place
            else:
                hide_tab(self.nb, page)
        if mode == "audio":
            self.subs.rows.pack_forget()
        elif not self.subs.rows.winfo_manager():
            self.subs.rows.pack(fill="x")
        if mode != "encode":
            self.subs.burn_cb.pack_forget()
        elif not self.subs.burn_cb.winfo_manager():
            self.subs.burn_cb.pack(side="left", padx=px(16))

    # ── Video or sound only ──────────────────────────────────────────
    def save_as_code(self) -> str:
        """What the download is saved as: a VIDEO_TYPES or AUDIO_TYPES code."""
        return SAVE_AS.code_of(self.quality.save_as.get(), "mp4")

    def audio_wanted(self) -> bool:
        return self.save_as_code() in AUDIO_TYPES

    def _sound_format(self) -> str | None:
        return self.save_as_code() if self.audio_wanted() else None

    def set_save_as(self, code: str) -> None:
        """Save as *code* (a container or a sound format): the Download Mode,
        the Encode and Audio pages and the file name follow."""
        q = self.quality
        self.auto_audio = False
        self._syncing = True
        try:
            q.save_as.set(SAVE_AS[code])
            if code in AUDIO_TYPES:
                self.audio.format.set(code)
                q.mode.set("audio")
                q.filter.set("audio")
            else:
                self.encode.container.set(code)
                if q.mode.get() == "audio":
                    q.mode.set("copy")
                if q.filter.get() == "audio":
                    q.filter.set("all")
                    q.apply_filter()
            self._retype(code)
        finally:
            self._syncing = False
        q.show_sound_only(code in AUDIO_TYPES)  # the picture list doesn't apply to sound
        q.show_note()

    def _picked_elsewhere(self, var: tk.StringVar) -> None:
        code = var.get()
        if not self._syncing and code != self.save_as_code():
            self.set_save_as(code)

    def mode_clicked(self) -> None:
        if self.quality.mode.get() == "audio":
            self.set_save_as(self.audio.format.get())
        elif self.audio_wanted():
            self.set_save_as(self.encode.container.get())

    def filter_clicked(self) -> None:
        if self.quality.filter.get() == "audio":
            if not self.audio_wanted():
                self.set_save_as(self.audio.format.get())
            return
        if self.audio_wanted():  # a picture size: a video is wanted after all
            self.set_save_as(self.encode.container.get())
        self.quality.apply_filter()

    def follow_picture(self, info: dict[str, Any]) -> None:
        """A link with no picture (a podcast, a music site) is saved as sound only;
        the next link with a picture goes back to video, unless the person chose
        sound only themselves."""
        if yto.sound_only(info):
            if not self.audio_wanted():
                self.set_save_as(self.audio.format.get())
                self.auto_audio = True
        elif self.auto_audio and self.audio_wanted():
            self.set_save_as(self.encode.container.get())

    def show_video(self, info: dict[str, Any]) -> None:
        """A fetched video's qualities and subtitle languages (and video or sound)."""
        self.quality.show_formats(info.get("formats", []))
        self.subs.show_languages(info)

    # ── Read once, for a download ────────────────────────────────────
    def options(self) -> yto.Options:
        """The yt-dlp options (ValueError: the playlist's list of videos can't be read)."""
        return self.playlists.apply(ytdlp_options(self.network, self.subs, self.sponsor))

    def request(self, *, playlist: bool, section: tuple[float, float] | None) -> yto.Request:
        """Everything chosen, as one plain value (read on the Tk thread; ValueError:
        a box can't be read)."""
        return yto.Request(
            mode=yto.Mode(self.quality.mode.get()),
            fmt=self.quality.chosen_format(),
            container=self.encode.container.get(),
            playlist=playlist,
            sound=self.audio.value(),
            subtitles=self.subs.value(),
            options=self.options(),
            section=section,
            encode=self.encode.value(),
        )

    def batch_argv(self, ytdlp: str) -> Callable[[str], list[str]]:
        """The command for a queued link, as "Save as" says now: a video in its
        container, or sound only (ValueError: a box can't be read)."""
        return partial(
            yto.batch_argv,
            ytdlp,
            save_as=self.save_as_code(),
            sound=self.audio.value(),
            options=self.options(),
            audio=self.audio_wanted(),
        )
