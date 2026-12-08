"""Tracks & Remux on the Qt window: tracks kept, dropped, ordered and labelled."""

from __future__ import annotations

import os

import pytest

from tests.engine.test_tracks import multi, streams  # noqa: F401 - the fixture

pytestmark = [pytest.mark.qt]


def _fresh(qt, path):
    page = qt.open("tracks")
    page.plan.inputs = []
    page.load_file(path)
    return page


def test_the_page_shows_its_settings(qt):
    qt.open("tracks")
    texts = qt.texts("tracks")
    assert "Tracks & Remux" in texts
    assert "Keep chapters" in texts
    assert "REMUX  (no re-encoding)" in texts


def test_nothing_chosen_says_so(qt):
    page = qt.open("tracks")
    page.plan.inputs = []
    page.render()
    page.add_track_file()
    assert len(qt.messages("warning")) == 2


@pytest.mark.ffmpeg
def test_a_language_left_out(qt, multi, outdir):  # noqa: F811
    page = _fresh(qt, multi)
    ticks = page.languages.ticks
    assert [t["code"] for t in ticks] == ["eng", "spa", "fra"] and all(t["kept"] for t in ticks)
    page.languages.toggle("eng", False)
    assert [r["keep"] for r in page.rows] == [True, False, True, False, True, True]
    page.select(1)  # unticking the English sound in the list...
    page.toggle_keep()  # ...and ticking it again ticks its language too
    assert page.languages.kept("eng")
    page.toggle_keep()
    assert not page.languages.kept("eng")
    out = str(outdir / "no_english.mkv")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error"), qt.messages("error")
    data = streams(out)
    got = [(s["codec_type"], s.get("tags", {}).get("language", "und")) for s in data["streams"]]
    assert got == [("video", "und"), ("audio", "spa"), ("subtitle", "fra"), ("attachment", "und")]


@pytest.mark.ffmpeg
def test_mkv_keeps_the_choices(qt, multi, outdir):  # noqa: F811
    page = _fresh(qt, multi)
    assert len(page.rows) == 6
    page.select(2)  # Spanish audio: drop it
    page.toggle_keep()
    page.select(4)  # French ASS: first subtitle, default + forced
    page.move(-1)
    page.default_var.set(True)
    page.forced_var.set(True)
    page.title_var.set("Français")
    page.apply_edit()
    page.file_title.set("My film")
    out = str(outdir / "remux.mkv")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.file_title.set("")
    assert not qt.messages("error"), qt.messages("error")
    data = streams(out)
    got = [
        (s["codec_type"], s.get("codec_name"), s.get("tags", {}).get("language", "und"))
        for s in data["streams"]
    ]
    assert got[:4] == [
        ("video", "h264", "und"),
        ("audio", "aac", "eng"),
        ("subtitle", "ass", "fra"),
        ("subtitle", "subrip", "eng"),
    ]
    fr = data["streams"][2]
    assert fr["disposition"]["default"] == 1 and fr["disposition"]["forced"] == 1
    assert fr["tags"]["title"] == "Français" and data["format"]["tags"]["title"] == "My film"


@pytest.mark.ffmpeg
def test_mp4_explains_and_converts(qt, multi, outdir):  # noqa: F811
    from gui.pages.transcoder.tracks import CONTAINERS

    page = _fresh(qt, multi)
    page.container_var.set(CONTAINERS["mp4"])
    assert "converted to MP4 text subtitles" in page.notes and "only go into MKV" in page.notes
    out = str(outdir / "remux.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.container_var.set(CONTAINERS["mkv"])
    assert not qt.messages("error"), qt.messages("error")
    types = [(s["codec_type"], s.get("codec_name")) for s in streams(out)["streams"]]
    assert types[3:] == [("subtitle", "mov_text"), ("subtitle", "mov_text")]


@pytest.mark.ffmpeg
def test_a_track_added_with_a_delay_and_one_saved(qt, multi, media, outdir):  # noqa: F811
    page = _fresh(qt, multi)
    page.add_file(media["mp3"], delay=0.5, language="deu")
    assert page.plan.tracks[-1].language == "deu" and page.plan.tracks[-1].delay == 0.5
    out = str(outdir / "added.mkv")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    added = next(s for s in streams(out)["streams"] if s.get("tags", {}).get("language") == "deu")
    assert added["codec_name"] == "mp3"
    page.extract(4, str(outdir / "fr.ass"))
    qt.wait_idle()
    assert "Bonjour" in open(outdir / "fr.ass", encoding="utf-8").read()
    assert os.path.getsize(outdir / "fr.ass") > 0


@pytest.mark.ffmpeg
def test_editor_changes_stay_with_their_track(qt, multi):  # noqa: F811
    page = _fresh(qt, multi)
    page.select(2)
    page.title_var.set("Commentary")  # typed, not yet saved
    page.select(3)  # another row: the title goes with the first one
    assert page.plan.tracks[2].title == "Commentary"
    assert page.plan.tracks[3].title != "Commentary"
    assert page.title_var.get() == page.plan.tracks[3].title
