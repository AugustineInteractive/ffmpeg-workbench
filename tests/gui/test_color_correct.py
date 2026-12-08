"""Colour Corrector on the Qt window: looks, auto fixes, the grade rendered."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core.ops import color_correct as cc

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    page = qt.open("color_correct")
    texts = qt.texts("color_correct")
    for name in ("Exposure (stops)", "Highlights", "Hue rotate (degrees)", "Sharpen", "Tone"):
        assert name in texts
    assert set(page.sliderVars) == set(cc.CONTROLS)


def test_no_source_says_so(qt):
    page = qt.open("color_correct")
    page.src_row.set("")
    page.render()
    assert qt.messages("warning")


def test_a_look_sets_the_sliders_and_reset_puts_them_back(qt):
    page = qt.open("color_correct")
    page.applyLook("Punchy")
    assert page.sliders["contrast"].get() == pytest.approx(1.18)
    assert "unsharp" in page.chain()
    page.resetAll()
    assert page.chain() == ""


@pytest.mark.ffmpeg
def test_colour_correct_render(qt, media, tmp_path):
    page = qt.open("color_correct")
    page.resetAll()
    page.src_row.set(media["hevc10"])
    page.applyLook("Punchy")
    out = str(tmp_path / "graded.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.has_audio and info.duration > 3.5
    assert info.require_video().pix_fmt in ("yuv420p", "yuv420p10le")
    page.resetAll()


@pytest.mark.ffmpeg
def test_colour_corrector_auto_fix_then_reset(qt, media, tmp_path):
    page = qt.open("color_correct")
    page.src_row.set(media["h264"])
    page.auto_levels.text.set(page.auto_levels.labels[2])
    page.auto_wb_var.set(True)
    page.sliders["saturation"].set(1.3)
    assert page.auto_levels.value is cc.AutoLevels.COLOUR
    assert page.chain().startswith("grayworld,normalize=") and "saturation=1.300" in page.chain()
    out = str(tmp_path / "auto_fixed.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error") and not qt.messages("warning")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.has_audio and info.duration > 3.5
    page.resetAll()
    assert page.chain() == "" and not page.auto_wb_var.get()
