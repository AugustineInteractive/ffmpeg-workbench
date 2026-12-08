"""gui/pages/social/youtube/settings.py - the download settings: their pages
(pages.py, quality.py, login.py) kept in step with one "Save as" choice, and
read into one plain request."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Any

from PySide6.QtCore import Property, QObject, Signal

from core.ops import youtube as yto
from gui.kit.var import StringVar
from gui.pages.social.youtube.login import LoginPanel
from gui.pages.social.youtube.pages import (
    AudioPage,
    EncodePage,
    NetworkPage,
    PlaylistPage,
    SponsorPage,
    SubsPage,
    ytdlp_options,
)
from gui.pages.social.youtube.quality import QualityPage
from gui.pages.social.youtube.shared import AUDIO_TYPES, SAVE_AS

#: the pages, in the order they're shown (the login page is the last)
PAGES = ("quality", "encode", "audio", "subs", "sponsor", "playlists", "network", "login")


class DownloadSettings(QObject):
    """The settings under the video's facts.  Sound only or video is one choice -
    made in "Save as", the Download Mode, the filter, the Encode page's container
    or the Audio page - and the rest follows; *retype* gives the file to save the
    new extension."""

    page_part = True
    modeChanged = Signal()
    tabChanged = Signal()

    def __init__(self, retype: Callable[[str], object]) -> None:
        super().__init__()
        self._retype = retype
        self._syncing = False
        self._tab = "quality"
        self.auto_audio = False  # sound only was chosen by the app, for a link with no picture
        self.quality = QualityPage(
            sound=self._sound_format,
            on_save_as=lambda: self.set_save_as(self.save_as_code()),
            on_filter=self.filter_clicked,
            on_mode=self.mode_clicked,
        )
        self.encode = EncodePage()
        self.audio = AudioPage()
        self.subs = SubsPage()
        self.sponsor = SponsorPage()
        self.playlists = PlaylistPage()
        self.network = NetworkPage()
        self.login = LoginPanel()  # PO tokens and the person's own login (saved)
        self._follow_choices()

    # ── what the QML shows ───────────────────────────────────────────
    def _g_parts(self) -> dict[str, QObject]:
        return {name: getattr(self, name) for name in PAGES}

    def _g_mode(self) -> str:
        return self.quality.mode.get()

    def _g_tab(self) -> str:
        return self._tab

    def _s_tab(self, name: str) -> None:
        if name != self._tab:
            self._tab = name
            self.tabChanged.emit()

    pages = Property("QVariantMap", _g_parts, constant=True)  # type: ignore[assignment]
    mode = Property(str, _g_mode, notify=modeChanged)  # type: ignore[assignment]
    tab = Property(str, _g_tab, _s_tab, notify=tabChanged)  # type: ignore[assignment]

    def show_tab(self, name: str) -> None:
        self._s_tab(name)

    def _follow_choices(self) -> None:
        """Keep the pages in step with what is chosen."""
        # a format picked on the Encode or Audio page becomes "Save as" too
        for var in (self.encode.container, self.audio.format):
            var.trace_add("write", partial(self._picked_elsewhere, var))
        self.quality.mode.trace_add("write", lambda *_: self.show_mode_pages())
        self.show_mode_pages()
        self.quality.show_note()

    def show_mode_pages(self) -> None:
        """Only what applies to the download mode shows: the Encode page when
        re-encoding, the Audio Only page for sound only, the subtitle options when
        there is a picture (burning them in only when re-encoding)."""
        mode = self.quality.mode.get()
        if (self._tab == "encode" and mode != "encode") or (
            self._tab == "audio" and mode != "audio"
        ):
            self._s_tab("quality")
        self.modeChanged.emit()

    # ── video or sound only ──────────────────────────────────────────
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

    def _picked_elsewhere(self, var: StringVar, *_trace: object) -> None:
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

    # ── read once, for a download ────────────────────────────────────
    def options(self) -> yto.Options:
        """The yt-dlp options (ValueError: the playlist's list of videos can't be read)."""
        return self.playlists.apply(ytdlp_options(self.network, self.subs, self.sponsor))

    def request(self, *, playlist: bool, section: tuple[float, float] | None) -> yto.Request:
        """Everything chosen, as one plain value (ValueError: a box can't be read)."""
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
