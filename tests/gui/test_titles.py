"""Animated Titles on the Qt window: cards added, removed, timed from the preview,
checked, previewed and burned in."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core.ops import titles as titles_ops

pytestmark = [pytest.mark.qt]

NASTY_TEXT = "Don't stop: 50% off, {now} [ok]; \\o/ \\N é"


def _no_errors(qt):
    assert not qt.messages("error"), qt.messages("error")
    assert not qt.messages("warning"), qt.messages("warning")


def test_the_page_shows_its_cards(qt):
    page = qt.open("titles")
    texts = qt.texts("titles")
    assert "Lower third (sliding bar)" in texts or page.rows[0].style.get() in texts
    assert "Jane Smith" in [r.line1.get() for r in page.rows]
    assert "Card 1" in texts


def test_cards_added_removed_and_timed_from_the_preview(qt):
    page = qt.open("titles")
    n = len(page.rows)
    page.addCard()
    assert len(page.rows) == n + 1
    new = page.rows[-1]
    assert ff.parse_time(new.start.get()) == pytest.approx(
        ff.parse_time(page.rows[-2].start.get()) + 5
    )
    page.pos_var.set(2.0)
    page.useCard(new)
    page.mark_in()
    assert ff.parse_time(new.start.get()) == pytest.approx(2.0)
    page.pos_var.set(4.5)
    page.mark_out()
    assert new.duration.get() == "2.5"
    page.removeCard(new)
    assert len(page.rows) == n and new not in page.rows
    assert [r.title for r in page.rows] == [f"Card {i}" for i in range(1, n + 1)]


def test_bad_cards_are_explained(qt, media):
    page = qt.open("titles")
    page.load_file(media["h264"])
    first = page.rows[0]
    first.duration.set("long")
    page.render()
    assert any("duration" in m for m in qt.messages("warning"))
    first.duration.set("4")
    qt.reset()
    first.start.set("1:00:00")
    page.render()
    assert any("starts after the video ends" in m for m in qt.messages("warning"))
    first.start.set("1")


@pytest.mark.ffmpeg
def test_the_preview_shows_the_titles(qt, media):
    page = qt.open("titles")
    page.load_file(media["h264"])
    qt.wait_for(lambda: ".ass" in page.preview._vf, 10)
    qt.wait_for(lambda: page.preview.current_image() is not None, 30)


@pytest.mark.ffmpeg
@pytest.mark.parametrize("source", ["h264", "vertical_noaudio"])
def test_titles_render(qt, media, outdir, source):
    from gui.pages.social.titles import STYLES

    page = qt.open("titles")
    page.load_file(media[source])
    for r in list(page.rows):
        page._remove(r)
    for i, style in enumerate(STYLES):
        row = page.add_card(titles_ops.Card(style, NASTY_TEXT, "line two", i * 0.6, 1.0))
        assert row in page.rows
    out = str(outdir / f"titles_{source}.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle(240)
    _no_errors(qt)
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.duration >= 1.5
