"""Video Downloader: the "Playlists" page - only some of a playlist's videos,
and skipping the ones downloaded before (so a playlist downloaded again only
brings what is new).  Both apply to playlists and the batch queue; a single
video asked for is always downloaded."""

from __future__ import annotations

import tkinter as tk
from dataclasses import replace

from core.i18n import t
from core.ops import youtube as yto
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.tktyped import on_write
from tabs.social.youtube.shared import labeled_entry


class PlaylistPage:
    """Which videos of a playlist, and whether those downloaded before are skipped."""

    def __init__(self, page: tk.Misc) -> None:
        self.items = tk.StringVar()
        labeled_entry(page, t("downloader.only_these_videos"), self.items, width=24)
        self._hint = tk.Label(
            page, text=t("downloader.only_these_videos_hint"), font=(UI_FONT, 8), bg=CLR["bg"]
        )
        self._hint.pack(anchor="w", padx=px(20))
        on_write(self.items, self._check)
        self.skip_before = tk.BooleanVar(value=False)
        tk.Checkbutton(
            page,
            text=t("downloader.skip_videos_downloaded_before"),
            variable=self.skip_before,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
        ).pack(anchor="w", padx=px(4), pady=px(6, 0))
        tk.Label(
            page,
            text=t("downloader.skip_videos_downloaded_before_hint"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            justify="left",
        ).pack(anchor="w", padx=px(20))
        self._check()

    def _check(self) -> None:
        """The hint turns red while the list can't be read."""
        try:
            yto.playlist_items(self.items.get())
        except ValueError:
            self._hint.config(fg=CLR["red"])
        else:
            self._hint.config(fg=CLR["fgdim"])

    def apply(self, options: yto.Options) -> yto.Options:
        """*options* with this page's choices.  ValueError (a sentence) when the
        list of videos can't be read."""
        archive = yto.archive_file() if self.skip_before.get() else ""
        return replace(options, items=yto.playlist_items(self.items.get()), archive=archive)
