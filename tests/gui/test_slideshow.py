"""Slideshow Maker on the Qt window: slides, their editor, music, the render."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core.ops import slideshow as ss

pytestmark = [pytest.mark.qt]

NASTY = "It's 50% {off}: \"now\" \\o/"


def _open(qt):
    page = qt.open("slideshow")
    page.clear()
    page.set_music([])
    return page


def _still(path, size):
    src = f"testsrc2=s={size}:d=1"
    ff.check([ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", src, "-frames:v", "1", str(path)])
    return str(path)


def test_the_page_shows_its_settings(qt):
    _open(qt)
    texts = qt.texts("slideshow")
    assert "Slideshow Maker" in texts
    assert "Change slides on the beat" in texts
    assert "Surprise me" in texts


def test_nothing_added_says_so(qt):
    page = _open(qt)
    page.render()
    assert "Add some photos, GIFs or videos first." in qt.messages("warning")


def test_surprise_me_changes_the_look(qt):
    page = _open(qt)
    before = (page._show.transition.get(), page._show.motion.get(), page._show.fit.get())
    qt.click("slideshow", "Surprise me")
    after = (page._show.transition.get(), page._show.motion.get(), page._show.fit.get())
    assert all(a != b for a, b in zip(before, after, strict=True))


@pytest.mark.ffmpeg
def test_the_editor_follows_the_chosen_slide(qt, media):
    page = _open(qt)
    assert page.add_paths([media["png"], media["h264"]]) == 2
    page.choose(0)
    assert page._editor.kind == "photo"
    page._editor.caption.set("Hello")
    page._editor.seconds.set("3")
    assert page.slides[0].caption == "Hello" and page.slides[0].seconds == 3.0
    assert page.rows[0]["time"] == "3s" and page.rows[0]["caption"] == "Hello"
    page.choose(1)
    assert page._editor.kind == "video" and page._editor.caption.get() == ""
    page.add_card()  # after the chosen slide
    assert page.slides[2].kind is ss.Kind.CARD and page._editor.kind == "card"
    page._editor.card_title.set("Chapter two")
    assert page.slides[2].card is not None and page.slides[2].card.title == "Chapter two"
    page.move(-1)
    assert page.slides[1].kind is ss.Kind.CARD and page.chosen == 1
    page.remove()
    assert len(page.slides) == 2


@pytest.mark.ffmpeg
@pytest.mark.parametrize("trans", ["fade", "cut"])
def test_slideshow(qt, media, tmp_path, trans):
    from gui.pages.social.slideshow.shared import TRANSITIONS

    page = _open(qt)
    portrait = _still(tmp_path / "portrait.jpg", "600x900")
    assert page.add_paths([media["png"], portrait, media["png"]]) == 3
    page.slides[0].caption = NASTY
    page._show.seconds.set("2")
    page._show.trans_seconds.set("0.5")
    page._show.transition.set(TRANSITIONS[trans])
    page.set_music([(media["mp3"], ff.duration_of(media["mp3"]))])
    out = tmp_path / f"slides_{trans}.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page._show.seconds.set("4")
    page._show.trans_seconds.set("1.0")
    page._show.transition.set(TRANSITIONS["fade"])
    assert not qt.messages("error") and not qt.messages("warning")
    info = ff.probe(str(out), use_cache=False)
    expected = 6.0 - (1.0 if trans == "fade" else 0.0)
    assert info.duration == pytest.approx(expected, abs=0.2)
    assert (info.width, info.height) == (1920, 1080) and info.has_audio


@pytest.mark.ffmpeg
def test_every_kind_fitted_to_the_music(qt, media, tmp_path):
    page = _open(qt)
    gif = str(tmp_path / "loop.gif")
    ff.check([ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=s=200x150:r=10:d=1", gif])
    assert page.add_paths([media["png"], gif, media["h264"], str(tmp_path / "notes.txt")]) == 3
    qt.wait_for(
        lambda: all(s.length is not None for s in page.slides if s.kind is not ss.Kind.PHOTO), 30
    )
    video = page.slides[2]
    assert video.kind is ss.Kind.VIDEO and video.has_audio and video.sound
    page.choose(2)
    page._editor.part.set(1.0, 3.0)
    assert (video.start, video.end) == (1.0, 3.0)
    page.choose(0)
    page.add_card()
    assert [s.kind for s in page.slides] == [
        ss.Kind.PHOTO,
        ss.Kind.CARD,
        ss.Kind.ANIMATION,
        ss.Kind.VIDEO,
    ]
    page.slides[0].transition = "squares"
    page._show.trans_seconds.set("0.5")
    page._show.size.set("1280×720 (HD)")
    song = ff.duration_of(media["mp3"])
    page.set_music([(media["mp3"], song)])
    page._music.fit.set(True)
    page._music.on_beat.set(True)
    slides, joins, _music = page._plan()
    total = ss.timeline([s.seconds for s in slides], joins)[1]
    assert total == pytest.approx(song, abs=0.05) and slides[3].seconds == pytest.approx(2.0)
    out = tmp_path / "mixed.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page._show.trans_seconds.set("1.0")
    page._show.size.set("1920×1080 (YouTube)")
    page._music.fit.set(False)
    page._music.on_beat.set(False)
    assert not qt.messages("error") and not qt.messages("warning")
    info = ff.probe(str(out), use_cache=False)
    assert (info.width, info.height) == (1280, 720) and info.has_audio
    assert info.duration == pytest.approx(song, abs=1.0)
