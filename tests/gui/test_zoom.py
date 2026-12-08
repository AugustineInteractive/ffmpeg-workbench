"""Animated Zoom on the Qt window: the moves, i and o, the render keeps the length."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core import filters as fl
from gui.pages.visuals.zoom import MODES

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    page = qt.open("zoom")
    texts = qt.texts("zoom")
    assert "Keep in view - X %" in texts and "(empty = the end)" in texts
    assert page.fields["p_zoom"].get() == "1.5"


def test_a_zoom_that_ends_before_it_starts_is_explained(qt, media):
    page = qt.open("zoom")
    page.src_row.set(media["h264"])
    page.fields["p_end"].set("0.5")
    page.render()
    assert qt.messages("warning") == ["The zoom must end after it starts."]
    page.fields["p_end"].set("3")


def test_i_and_o_mark_the_move_at_the_frame_shown(qt):
    page = qt.open("zoom")
    page.mode_var.set(MODES["punch"])
    page.pos_var.set(2.0)
    page.mark_in()
    page.pos_var.set(4.5)
    page.mark_out()
    assert page.params(6.0)["start"] == pytest.approx(2.0)
    assert page.params(6.0)["end"] == pytest.approx(4.5)
    page.fields["p_start"].set("1")
    page.fields["p_end"].set("3")


@pytest.mark.ffmpeg
def test_the_preview_shows_the_zoom(qt, media):
    page = qt.open("zoom")
    page.load_file(media["h264"])
    qt.wait_for(lambda: "zoompan" in page.preview._vf or "crop" in page.preview._vf, 10)
    qt.wait_for(lambda: page.preview.current_image() is not None, 30)


@pytest.mark.ffmpeg
@pytest.mark.parametrize("gpu", [False, True])
def test_animated_zoom_with_shake_keeps_length(qt, media, tmp_path, monkeypatch, gpu):
    if gpu and not fl.vulkan_ok():
        pytest.skip("no Vulkan GPU")
    monkeypatch.setattr(fl, "vulkan_ok", lambda: gpu)
    page = qt.open("zoom")
    page.src_row.set(media["h264"])
    page.mode_var.set(MODES["kenburns"])
    page.shake_var.set(5)
    assert "sin(2*PI*" in page._exprs(6.0)[1]
    out = str(tmp_path / f"zoom_{gpu}.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.shake_var.set(0)
    page.mode_var.set(MODES["punch"])
    assert not qt.messages("error") and not qt.messages("warning")
    src = ff.probe(media["h264"])
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(src.duration, abs=0.15)
    assert info.require_video().fps == pytest.approx(src.require_video().fps, abs=0.05)
