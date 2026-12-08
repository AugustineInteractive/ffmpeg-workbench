"""Watermarker on the Qt window: a text mark placed, tiled, moving, at times."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core.ops import text_watermark as tw

pytestmark = [pytest.mark.qt]


def _page(qt):
    from gui.pages.social import watermark

    return qt.open("watermark"), watermark


def test_the_page_shows_its_settings(qt):
    qt.open("watermark")
    texts = qt.texts("watermark")
    assert "Watermarker" in texts
    assert "Fade in and out" in texts
    assert "BURN WATERMARK" in texts


def test_no_text_is_refused(qt, media, tmp_path):
    page, _mod = _page(qt)
    page.src_row.set(media["h264"])
    page.text_var.set("  ")
    page.out_row.set(str(tmp_path / "never.mp4"))
    page.render()
    page.text_var.set("© My Channel")
    assert "Type the watermark text." in qt.messages("warning")
    qt.pump(0.6)


def test_bad_times_are_explained(qt, media, tmp_path):
    page, _mod = _page(qt)
    page.src_row.set(media["h264"])
    page.always_var.set(False)
    page.ranges_var.set("5-2")
    page.out_row.set(str(tmp_path / "never.mp4"))
    page.render()
    page.always_var.set(True)
    page.ranges_var.set("0-5, 20-25")
    assert qt.messages("warning")
    assert not page.job.busy
    qt.pump(0.6)


@pytest.mark.ffmpeg
def test_clicking_the_picture_places_it(qt, media):
    page, mod = _page(qt)
    page.load_file(media["h264"])
    qt.wait_for(lambda: page.video["w"] > 0, 10)
    page.placeAt(0.25, 0.75)
    assert page.place_var.get() == mod.PLACE_LABELS["custom"]
    assert (page.cx_var.get(), page.cy_var.get()) == ("25", "75")
    qt.wait_for(lambda: ".ass" in page.compare.view_after._vf, 5)
    page.place_var.set(mod.PLACE_LABELS["br"])


def test_a_tiled_mark_is_set_at_a_slant(qt):
    page, mod = _page(qt)
    page.place_var.set(mod.PLACE_LABELS["tile"])
    assert page.angle_var.get() == "-30"
    page.place_var.set(mod.PLACE_LABELS["br"])
    page.angle_var.set("0")


@pytest.mark.ffmpeg
@pytest.mark.parametrize("place", ["br", "bounce", "jump"])
def test_burnt_in(qt, media, tmp_path, place):
    page, _mod = _page(qt)
    page.src_row.set(media["vertical_noaudio"])
    page.text_var.set("O'Brien {x} 50% \\o/")
    page.place_var.set(tw.PLACES[place])
    page.always_var.set(place != "jump")
    page.ranges_var.set("0-1.5")
    out = tmp_path / f"wm_{place}.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.place_var.set(tw.PLACES["br"])
    page.always_var.set(True)
    assert not qt.messages("error")
    info = ff.probe(str(out), use_cache=False)
    assert info.has_video and info.duration >= 1.5


@pytest.mark.ffmpeg
def test_moved_by_keyframes(qt, media, tmp_path):
    from core import keyframes as kf

    page, _mod = _page(qt)
    page.load_file(media["h264"])
    page.motion.on_var.set(True)
    assert len(page.motion.key_list) == 1  # starting where the mark is
    page.motion.set_keys([kf.Key(0, 20, 20, 80, 0, 1.0), kf.Key(3, 80, 70, 150, 30, 0.6)])
    page.placeAt(0.5, 0.5)  # moves the chosen key, not the mark
    assert page.motion.key_list[0].x == 50
    out = tmp_path / "wm_kf.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.motion.on_var.set(False)
    page.motion.key_list = []
    assert not qt.messages("error")
    assert ff.probe(str(out), use_cache=False).has_video
