"""Video Downloader: only some of a playlist's videos, and skipping the ones
downloaded before (core/ops/youtube.py and the "Playlists" page)."""

from __future__ import annotations

import os

import pytest

from core.ops import youtube as yto

LIST = "https://example.com/playlist?list=PL123"


@pytest.mark.parametrize(
    ("typed", "items"),
    [("", ""), ("  ", ""), ("1-10, 15", "1-10,15"), ("3", "3"), ("2-4,7 , 9-12", "2-4,7,9-12")],
)
def test_a_list_of_videos_is_read(typed, items):
    assert yto.playlist_items(typed) == items


@pytest.mark.parametrize("typed", ["a", "1-", "0", "5-2", "1,,2", "1 2", "-3", "1-3-5"])
def test_a_list_that_cant_be_read_is_explained(typed):
    with pytest.raises(ValueError, match="counted from 1"):
        yto.playlist_items(typed)


def _request(options: yto.Options, *, playlist: bool) -> yto.Request:
    return yto.Request(
        mode=yto.Mode.COPY,
        fmt="best",
        container="mp4",
        playlist=playlist,
        sound=yto.Sound(format="mp3", quality="0", thumbnail=False, metadata=False),
        subtitles=None,
        options=options,
        section=None,
        encode=None,  # type: ignore[arg-type] - not used when copying
    )


def test_the_choices_reach_playlists_and_the_queue_but_not_one_video(monkeypatch):
    monkeypatch.setattr(yto, "base_argv", lambda *a, **k: ["yt-dlp"])
    opts = yto.Options(items="1-3", archive="/data/downloaded_before.txt")
    cmd = yto.single_argv("yt-dlp", LIST, _request(opts, playlist=True), "out.mp4")
    assert cmd[cmd.index("--playlist-items") + 1] == "1-3"
    assert cmd[cmd.index("--download-archive") + 1] == "/data/downloaded_before.txt"
    one = yto.single_argv("yt-dlp", LIST, _request(opts, playlist=False), "out.mp4")
    assert "--playlist-items" not in one and "--download-archive" not in one
    sound = yto.Sound(format="mp3", quality="0", thumbnail=False, metadata=False)
    queued = yto.batch_argv("yt-dlp", LIST, "mp4", sound, opts, audio=False)
    assert "--playlist-items" in queued and "--download-archive" in queued
    plain = yto.common_args(yto.Options())
    assert "--playlist-items" not in plain and "--download-archive" not in plain


def test_the_list_of_downloads_lives_in_the_apps_data_folder():
    from core.paths import data_dir

    assert yto.archive_file() == os.path.join(data_dir(), yto.ARCHIVE_NAME)


@pytest.mark.gui
def test_the_playlists_page(ui, monkeypatch):
    from tabs.base_tab import CLR

    tab = ui.open("Video Downloader")
    page = tab.settings.playlists
    page.items.set("")
    page.skip_before.set(False)
    assert tab.settings.options() == yto.Options(**{**_plain(tab), "items": "", "archive": ""})

    page.items.set("1-5, 9")
    page.skip_before.set(True)
    opts = tab.settings.options()
    assert (opts.items, opts.archive) == ("1-5,9", yto.archive_file())
    monkeypatch.setattr(yto, "base_argv", lambda *a, **k: ["yt-dlp"])
    queued = tab.settings.batch_argv("yt-dlp")(LIST)
    assert "--download-archive" in queued and "1-5,9" in queued

    page.items.set("ten to twenty")
    ui.pump(0.1)
    assert page._hint.cget("fg") == CLR["red"]
    with pytest.raises(ValueError):
        tab.settings.options()
    tab.batch.queue(LIST)
    tab.batch.download_all()
    assert ui.dialogs.warnings() and not tab.batch.running  # said, nothing started
    page.items.set("")
    page.skip_before.set(False)
    tab.batch.clear()


def _plain(tab) -> dict[str, object]:
    """The page's other options, as they are."""
    import dataclasses

    from tabs.social.youtube.pages import ytdlp_options

    s = tab.settings
    return dataclasses.asdict(ytdlp_options(s.network, s.subs, s.sponsor))
