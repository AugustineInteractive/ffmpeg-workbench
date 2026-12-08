"""Shortifier, Auto-Cropper, GIF Maker, Watermarker and Image Watermark."""

import pytest

from core.ops import gif_maker, image_watermark, text_watermark
from core.ops import shortifier as shortifier_ops


def test_pure_helpers():
    assert text_watermark.parse_ranges("0-5, 1:00-1:10") == [(0.0, 5.0), (60.0, 70.0)]
    with pytest.raises(ValueError):
        text_watermark.parse_ranges("5-2")
    segs = text_watermark.bounce_path(10, 1920, 1080, 300, 60, 200)
    assert segs[-1][1] == pytest.approx(10, abs=0.01)
    assert all(-1 <= x <= 1920 - 300 + 1 for s in segs for x in (s[2], s[4]))
    g = shortifier_ops.reframe_graph(1080, 1920, "crop", "left")
    assert "x=(iw-ow)*0.0" in g
    assert "paletteuse=dither=bayer:bayer_scale=4" in gif_maker.gif_graph(15, 480, 128, "bayer4")
    assert "scale=192:-1" in image_watermark.logo_graph(
        1280, 720, image_watermark.Logo(pct=15, opacity=1, place="br")
    )


def test_fit_speed_is_capped():
    from core.ops import shortifier as ops

    assert ops.fit_speed(30, 60) == 1.0
    assert ops.fit_speed(90, 60) == pytest.approx(1.5, abs=0.01)
    assert ops.fit_speed(600, 60) == ops.MAX_SPEED_UP
    assert ops.faster_audio(3.0) == "atempo=2.0,atempo=1.50000"
