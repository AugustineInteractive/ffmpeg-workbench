"""Video Downloader on the Qt window: a fetched link fills the page, one "Save
as" choice decides video or sound, the playlists page, the batch queue, a
cookies.txt dropped, and cancel stopping only the download."""

from __future__ import annotations

import dataclasses
import os
import sys
import threading

import pytest

from core.ops import youtube as yto

pytestmark = [pytest.mark.qt]

_INFO = {
    "title": "Big Buck Bunny",
    "duration": 60,
    "formats": [
        {"format_id": "137", "vcodec": "avc1.640028", "acodec": "none", "height": 1080},
        {"format_id": "248", "vcodec": "vp9", "acodec": "none", "height": 1080},
        {"format_id": "136", "vcodec": "avc1.4d401f", "acodec": "none", "height": 720},
    ],
    "chapters": [
        {"start_time": 0, "end_time": 20, "title": "Opening"},
        {"start_time": 20, "end_time": 60, "title": "The rest"},
    ],
}
LIST = "https://www.example.com/playlist?list=PL123"


@pytest.fixture
def downloader(qt, monkeypatch):
    from core import ytdlp

    monkeypatch.setattr(ytdlp, "ytdlp_path", lambda: "/opt/yt-dlp")
    monkeypatch.setattr(ytdlp, "fetch_info", lambda *_a, **_k: dict(_INFO))
    page = qt.open("youtube")
    monkeypatch.setattr(page.facts, "load_thumbnail", lambda _url: None)
    page.settings.set_save_as("mp4")
    page.save_to.var.set("")
    page.save_to.suggested = ""
    return page


def _fetched(qt, page):
    page.link.url.set("https://youtu.be/aqz-KE-bpKQ")
    page.fetch()
    qt.wait_for(lambda: len(page.settings.quality.options) > 2)


def test_the_page_shows_its_settings(qt):
    page = qt.open("youtube")
    texts = qt.texts("youtube")
    assert "Fetch Info" in texts and "Playlist" in texts
    assert page.settings.tab == "quality"
    assert page.settings.login.property("browserChoices")[0] == "Don't use"


def test_nothing_to_fetch_says_so(qt):
    page = qt.open("youtube")
    page.link.url.set("")
    page.fetch()
    assert qt.messages("warning")
    qt.reset()
    page.start_download()
    assert qt.messages("warning")


def test_the_quality_list_starts_with_the_shareable_choice(qt, downloader):
    page = downloader
    _fetched(qt, page)
    q = page.settings.quality
    assert q.current() == q.options[0][0] and q.chosen_format() == yto.SHARE
    assert page.facts.title.get() == "Big Buck Bunny" and page.facts.duration.get() == "00:01:00"
    assert page.save_to.var.get().endswith("Big Buck Bunny.mp4")
    # a filtered list: the row chosen is the row downloaded
    q.filter.set("720")
    q.apply_filter()
    assert q.current().startswith("720p")
    assert q.chosen_format().startswith("136+ba[acodec~=")
    q.filter.set("all")
    q.apply_filter()


def test_a_chapter_picked_is_the_part_downloaded(qt, downloader):
    page = downloader
    _fetched(qt, page)
    tr = page.time_range
    assert tr.chapterRows == ["00:00:00  Opening", "00:00:20  The rest"]
    assert tr.span() is None
    tr.pick_chapter(1)
    assert tr.trim.get() and tr.span() == (20.0, 60.0)
    tr.trim.set(False)


def test_the_link_starts_the_download_with_the_shareable_format(
    qt, downloader, monkeypatch, tmp_path
):
    page = downloader
    cmds: list[list[str]] = []
    monkeypatch.setattr(page.downloads, "stream", lambda cmd, *_a: cmds.append(list(cmd)))
    monkeypatch.setattr(yto, "base_argv", lambda *a, **k: ["/opt/yt-dlp"])
    _fetched(qt, page)
    request = page.settings.request(playlist=False, section=None)
    url = "https://youtu.be/aqz-KE-bpKQ"
    page.downloads.run(
        "/opt/yt-dlp", url, request, str(tmp_path / "x.mp4"), finished=print, duration=0
    )
    qt.wait_for(lambda: bool(cmds))
    cmd = cmds[-1]
    assert cmd[cmd.index("-f") + 1] == yto.SHARE


def test_one_save_as_choice_decides_video_or_sound(qt, downloader, monkeypatch, tmp_path):
    """Sound only is one choice - picked in "Save as", the Download Mode, the
    filter or the Audio page, or typed as song.mp3 - and the rest follows."""
    page = downloader
    s = page.settings
    _fetched(qt, page)
    page.save_to.var.set(str(tmp_path / "Big Buck Bunny.mp4"))
    s.set_save_as("mp3")
    assert s.quality.mode.get() == "audio" and s.audio.format.get() == "mp3"
    assert page.save_to.var.get().endswith("Big Buck Bunny.mp3")
    assert not s.quality.listed and "MP3" in s.quality.note
    assert s.mode == "audio"  # the Audio Only page shows, Encode doesn't
    s.quality.mode.set("copy")  # the Download Mode back to video
    s.mode_clicked()
    assert s.save_as_code() == "mp4" and page.save_to.var.get().endswith(".mp4")
    s.quality.filter.set("audio")  # the filter's "Sound only"
    s.filter_clicked()
    assert s.save_as_code() == "mp3" and s.quality.mode.get() == "audio"
    s.quality.filter.set("720")  # a picture size: a video after all
    s.filter_clicked()
    assert s.save_as_code() == "mp4" and s.quality.current().startswith("720p")
    s.audio.format.set("flac")  # the Audio page
    assert s.save_as_code() == "flac" and s.quality.mode.get() == "audio"
    s.encode.container.set("mkv")  # the Encode page
    assert s.save_as_code() == "mkv" and page.save_to.var.get().endswith(".mkv")

    ran: list[yto.Mode] = []
    monkeypatch.setattr(yto, "check_route", lambda *_a: None)
    monkeypatch.setattr(
        page.downloads, "run", lambda _y, _u, request, out, **_k: ran.append(request.mode) or out
    )
    page.save_to.var.set(str(tmp_path / "song.mp3"))  # typed: sound only
    page.start_download()
    assert ran == [yto.Mode.AUDIO] and s.save_as_code() == "mp3"
    page.downloads.reset()
    s.set_save_as("mp4")
    s.quality.filter.set("all")


def _plain(page) -> dict[str, object]:
    from gui.pages.social.youtube.pages import ytdlp_options

    s = page.settings
    return dataclasses.asdict(ytdlp_options(s.network, s.subs, s.sponsor))


def test_the_playlists_page(qt, monkeypatch):
    page = qt.open("youtube")
    pl = page.settings.playlists
    pl.items.set("")
    pl.skip_before.set(False)
    assert page.settings.options() == yto.Options(**{**_plain(page), "items": "", "archive": ""})
    pl.items.set("1-5, 9")
    pl.skip_before.set(True)
    opts = page.settings.options()
    assert (opts.items, opts.archive) == ("1-5,9", yto.archive_file())
    monkeypatch.setattr(yto, "base_argv", lambda *a, **k: ["yt-dlp"])
    queued = page.settings.batch_argv("yt-dlp")(LIST)
    assert "--download-archive" in queued and "1-5,9" in queued
    pl.items.set("ten to twenty")
    assert not pl.readable
    with pytest.raises(ValueError):
        page.settings.options()
    from core import ytdlp

    monkeypatch.setattr(ytdlp, "ytdlp_path", lambda: "/opt/yt-dlp")
    page.batch.queue(LIST)
    page.batch.download_all()
    assert qt.messages("warning") and not page.batch.running  # said, nothing started
    pl.items.set("")
    pl.skip_before.set(False)
    page.batch.clear()


def test_links_typed_into_the_batch_queue(qt):
    page = qt.open("youtube")
    b = page.batch
    b.clear()
    b.toggle()
    assert b.shown
    b.typedVar.set("https://a.example/1\n\n  https://a.example/2  \n")
    b.add_typed()
    assert [r[1] for r in b.rows] == ["https://a.example/1", "https://a.example/2"]
    assert b.typedVar.get() == ""
    b.clear()
    b.toggle()


def test_a_cookies_file_dropped_becomes_the_login(qt, tmp_path):
    from core import settings

    page = qt.open("youtube")
    cookies = tmp_path / "cookies.txt"
    cookies.write_text("# Netscape HTTP Cookie File\n.example.com\tTRUE\t/\tFALSE\t0\tk\tv\n")
    notes = tmp_path / "notes.txt"
    notes.write_text("just some notes\n")
    assert not page.load_file(str(notes))
    assert page.load_file(str(cookies))
    assert settings.YTDLP_COOKIES_FILE.get() == str(cookies)
    assert page.settings.tab == "login"
    page.settings.login.lvars["cookies"].set("")
    page.settings.tab = "quality"
    assert settings.YTDLP_COOKIES_FILE.get() == ""


def test_cancel_kills_the_download_not_the_app(qt):
    page = qt.open("youtube")
    script = "import time\nwhile True: time.sleep(0.1)"
    done = []
    worker = threading.Thread(
        target=page.downloads.stream,
        args=([sys.executable, "-c", script], "https://www.example.com/", done.append),
        daemon=True,
    )
    worker.start()
    qt.wait_for(lambda: page.runner.active is not None, 10)
    child = page.runner.active
    page.cancel()
    worker.join(10)
    assert child.poll() is not None  # the download is gone
    assert os.getpid()  # ...and we are still alive
    qt.wait_for(lambda: bool(done), 5)
    assert done[0] != 0
