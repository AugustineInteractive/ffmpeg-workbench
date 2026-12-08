"""Intro/Outro Maker on the Qt window: the card previewed, made alone or put
before / after a video, with a logo in the corner; dropped files go where they
belong."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core import proc

pytestmark = [pytest.mark.qt]

NASTY_TEXT = "Don't stop: 50% off, {now} [ok]; \\o/ \\N é"


def _no_errors(qt):
    assert not qt.messages("error"), qt.messages("error")
    assert not qt.messages("warning"), qt.messages("warning")


def _pixel(path: str, at: float, x: int, y: int) -> tuple[int, int, int]:
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-ss", str(at), "-i", path]
    vf = f"crop=1:1:{x}:{y},format=rgb24"
    r = ff.capture([*cmd, "-vf", vf, "-frames:v", "1", "-f", "rawvideo", "-"], text=False)
    assert r.returncode == 0 and len(r.stdout) == 3
    return r.stdout[0], r.stdout[1], r.stdout[2]


def test_the_page_shows_its_settings(qt):
    qt.open("intro_maker")
    texts = qt.texts("intro_maker")
    assert "My Channel" in texts
    assert "Fade from / to black" in texts


def test_an_empty_card_is_refused(qt):
    page = qt.open("intro_maker")
    page.card.title_var.set("")
    page.card.sub_var.set("")
    page.render()
    assert any("Enter a title" in m for m in qt.messages("warning"))
    page.card.title_var.set("My Channel")
    page.card.sub_var.set("Subscribe for more")


def test_dropped_files_go_where_they_belong(qt, media):
    from gui.pages.social.intro_maker.page import ATTACH

    page = qt.open("intro_maker")
    page.attach_var.set(ATTACH["none"])
    assert page.load_file(media["h264"])
    assert page.main_row.path == media["h264"] and page.attach_key() == "before"
    assert page.load_file(media["mp3"]) and page.card.music_row.path == media["mp3"]
    assert page.load_file(media["png"]) and page.card.bg_kind() == "file"
    assert page.card.bg_row.path == media["png"]
    for box in (page.main_row, page.card.music_row, page.card.bg_row):
        box.set("")
    page.attach_var.set(ATTACH["none"])


@pytest.mark.ffmpeg
def test_the_card_is_previewed(qt):
    page = qt.open("intro_maker")
    page.card.surprise()
    qt.wait_for(lambda: page.preview.current_image() is not None, 30)


@pytest.mark.ffmpeg
@pytest.mark.parametrize(
    "mode,bg,anim",
    [("none", "gradient", "typewriter"), ("both", "file", "slide"), ("before", "solid", "zoom")],
)
def test_intro_maker(qt, media, outdir, mode, bg, anim):
    from gui.pages.social.intro_maker.card import ANIMATIONS, BACKGROUNDS
    from gui.pages.social.intro_maker.page import ATTACH

    page = qt.open("intro_maker")
    card = page.card
    card.title_var.set(NASTY_TEXT)
    card.sub_var.set("Subscribe")
    card.bg_var.set(BACKGROUNDS[bg])
    card.bg_row.set(media["png"] if bg == "file" else "")
    card.music_row.set(media["mp3"] if bg == "file" else "")
    card.anim_var.set(ANIMATIONS[anim])
    card.dur_var.set("2")
    page.attach_var.set(ATTACH[mode])
    page.main_row.set(media["hevc10"] if mode != "none" else "")
    out = str(outdir / f"intro_{mode}.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle(300)
    _no_errors(qt)
    main = ff.duration_of(media["hevc10"])
    expected = {"none": 2.0, "both": main + 4.0, "before": main + 2.0}[mode]
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(expected, abs=0.25)
    assert info.has_audio and info.has_video
    if mode != "none":
        assert (info.width, info.height) == (1280, 720)
    card.bg_row.set("")
    card.music_row.set("")
    page.attach_var.set(ATTACH["none"])


@pytest.mark.ffmpeg
def test_a_logo_in_the_corner_of_an_intro(qt, media, outdir, tmp_path):
    from gui.pages.social.intro_maker.card import BACKGROUNDS, LOGO_PLACES
    from gui.pages.social.intro_maker.page import ATTACH

    logo = str(tmp_path / "logo.png")
    make = [ff.ffmpeg_path(), "-hide_banner", "-y", "-f", "lavfi", "-i", "color=c=red:s=80x80"]
    assert proc.run([*make, "-frames:v", "1", logo], timeout=60).ok
    page = qt.open("intro_maker")
    page.card.bg_var.set(BACKGROUNDS["black"])
    page.card.dur_var.set("2")
    page.card.fade_var.set(False)
    page.card.logo_row.set(logo)
    page.card.logo_place_var.set(LOGO_PLACES["bottom_right"])
    page.attach_var.set(ATTACH["before"])
    page.main_row.set(media["h264"])
    out = str(outdir / "intro_logo.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle(300)
    _no_errors(qt)
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(ff.duration_of(media["h264"]) + 2.0, abs=0.25)
    w, h = 1280, 720  # made at the video's size
    margin = round(720 * 0.05)
    r, g, b = _pixel(out, 1.5, w - margin - 30, h - margin - 30)
    assert r > 180 and g < 70 and b < 70  # the red logo
    r, g, b = _pixel(out, 1.5, 30, h - margin - 30)
    assert max(r, g, b) < 30  # black where there's no logo
    page.card.logo_row.set("")
    page.card.fade_var.set(True)
    page.attach_var.set(ATTACH["none"])
