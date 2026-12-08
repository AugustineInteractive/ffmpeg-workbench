"""Pro GIF Maker on the Qt window: GIFs and animated WebP, size limits, the fun."""

from __future__ import annotations

import os

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _gif(qt):
    from gui.pages.social import gif_maker

    page = qt.open("gif_maker")
    page.format.value = gif_maker.AnimFormat.GIF
    page.limit_var.set("")
    page.dur_var.set("2")
    return page, gif_maker


def test_the_page_shows_its_settings(qt):
    qt.open("gif_maker")
    texts = qt.texts("gif_maker")
    assert "Pro GIF Maker" in texts
    assert "Boomerang (forwards, then backwards)" in texts
    assert "CREATE GIF" in texts


@pytest.mark.ffmpeg
def test_start_and_end_here_follow_the_preview(qt, media):
    page, _mod = _gif(qt)
    page.load_file(media["h264"])
    qt.wait_for(lambda: page.preview.current_image() is not None, 30)
    page.pos_var.set(1.5)
    page.mark_in()
    assert page.start.var.get() == ff.format_time(1.5)
    page.pos_var.set(4.0)
    page.mark_out()
    assert page.dur_var.get() == "2.5"
    page.start.var.set("0")


@pytest.mark.ffmpeg
def test_a_bad_number_is_explained(qt, media, tmp_path):
    page, _mod = _gif(qt)
    page.src_row.set(media["h264"])
    page.fps_var.set("fast")
    page.out_row.set(str(tmp_path / "never.gif"))
    page.render()
    page.fps_var.set("15")
    assert any("Frame rate" in m for m in qt.messages("warning"))
    assert not page.job.busy
    qt.pump(0.6)


@pytest.mark.ffmpeg
@pytest.mark.parametrize("fmt,limit", [("gif", ""), ("gif", "0.4"), ("webp", "")])
def test_made(qt, media, tmp_path, fmt, limit):
    page, mod = _gif(qt)
    page.src_row.set(media["h264"])
    page.format.value = mod.AnimFormat(fmt)
    page.limit_var.set(limit)
    out = tmp_path / f"anim_{bool(limit)}.{fmt}"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.format.value = mod.AnimFormat.GIF
    assert not qt.messages("error")
    assert os.path.isfile(out)
    if limit:
        assert os.path.getsize(out) <= 0.4 * 1024 * 1024
    assert ff.probe(str(out), use_cache=False).require_video().codec.startswith(fmt)


@pytest.mark.ffmpeg
def test_boomerang_speed_and_caption(qt, media, tmp_path):
    page, _mod = _gif(qt)
    page.src_row.set(media["h264"])
    page.speed_var.set("2×")
    page.boomerang_var.set(True)
    page.caption_var.set("It's 100% {fine}")
    out = tmp_path / "meme.gif"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.speed_var.set("1×")
    page.boomerang_var.set(False)
    page.caption_var.set("")
    assert not qt.messages("error")
    assert ff.probe(str(out), use_cache=False).duration == pytest.approx(2.0, abs=0.2)


@pytest.mark.ffmpeg
def test_smooth_loop_is_shorter(qt, media, tmp_path):
    page, _mod = _gif(qt)
    page.src_row.set(media["h264"])
    page.seamless_var.set(True)
    out = tmp_path / "loop.gif"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.seamless_var.set(False)
    assert ff.probe(str(out), use_cache=False).duration == pytest.approx(1.5, abs=0.15)
