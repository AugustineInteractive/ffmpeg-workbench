"""The Shortifier on the Qt window: any video in a platform's shape and length."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core.ops import shortifier as ops

pytestmark = [pytest.mark.qt]


def _short(qt):
    from gui.pages.social import shortifier

    return qt.open("shortifier"), shortifier


def test_the_page_shows_its_settings(qt):
    qt.open("shortifier")
    texts = qt.texts("shortifier")
    assert "The Shortifier" in texts
    assert "(which part to keep when cropping)" in texts


def test_a_custom_size_is_checked(qt):
    page, mod = _short(qt)
    page.platform_var.set(mod.platform_label("custom"))
    page.cw_var.set("8")
    assert page.custom()
    with pytest.raises(ValueError):
        page.size()
    page.cw_var.set("721")
    page.ch_var.set("1281")
    assert page.size() == (720, 1280)
    page.platform_var.set(mod.platform_label("shorts"))


def test_picking_a_colour_means_a_coloured_background(qt):
    page, mod = _short(qt)
    page.colour_btn.pick("#204060")
    assert page.bg_var.get() == mod.BACKGROUNDS["colour"]
    assert "0x204060" in page.graph()
    page.bg_var.set(mod.BACKGROUNDS["blur"])


def test_nothing_chosen_says_so(qt):
    page, _mod = _short(qt)
    page.src_row.set("")
    page.render()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_the_preview_shows_the_result(qt, media):
    page, _mod = _short(qt)
    page.load_file(media["h264"])
    qt.wait_for(lambda: page.compare.view_after._vf != "", 10)
    assert "gblur" in page.compare.view_after._vf  # blurred background
    assert "[0:v]" not in page.compare.view_after._vf


@pytest.mark.ffmpeg
@pytest.mark.parametrize("layout", ["crop", "mirror"])
def test_shortified(qt, media, tmp_path, layout):
    page, mod = _short(qt)
    page.src_row.set(media["h264"])
    page.bg_var.set(mod.BACKGROUNDS[layout])
    out = tmp_path / f"short_{layout}.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.bg_var.set(mod.BACKGROUNDS["blur"])
    assert not qt.messages("error")
    info = ff.probe(str(out), use_cache=False)
    assert info.require_video().display_size == (1080, 1920) and info.has_audio


@pytest.mark.ffmpeg
@pytest.mark.parametrize("how,length", [("speed", 4.0), ("keep", 6.0)])
def test_too_long(qt, media, tmp_path, monkeypatch, how, length):
    monkeypatch.setitem(ops.PLATFORMS, "story", ops.Platform("Story", 1080, 1920, 4))
    page, mod = _short(qt)
    page.src_row.set(media["h264"])  # 6 s
    page.platform_var.set(mod.platform_label("story"))
    page.too_long_var.set(mod.TOO_LONG[how])
    out = tmp_path / f"short_{how}.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.too_long_var.set(mod.TOO_LONG["trim"])
    page.platform_var.set(mod.platform_label("shorts"))
    info = ff.probe(str(out), use_cache=False)
    assert info.duration == pytest.approx(length, abs=0.15) and info.has_audio
    assert info.require_audio().duration == pytest.approx(length, abs=0.15)


@pytest.mark.ffmpeg
def test_starts_part_way(qt, media, tmp_path, monkeypatch):
    monkeypatch.setitem(ops.PLATFORMS, "story", ops.Platform("Story", 1080, 1920, 3))
    page, mod = _short(qt)
    page.src_row.set(media["h264"])
    page.platform_var.set(mod.platform_label("story"))
    page.start.var.set("2")
    out = tmp_path / "from2.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.start.var.set("0")
    page.platform_var.set(mod.platform_label("shorts"))
    assert ff.probe(str(out), use_cache=False).duration == pytest.approx(3.0, abs=0.15)


def test_a_start_past_the_end_is_refused(qt, media, tmp_path):
    page, _mod = _short(qt)
    page.src_row.set(media["h264"])
    page.start.var.set("1:00")
    page.out_row.set(str(tmp_path / "never.mp4"))
    page.render()
    page.start.var.set("0")
    assert qt.messages("warning")
    assert not page.job.busy
    qt.pump(0.6)  # the box's own check of the file, before the session ends
