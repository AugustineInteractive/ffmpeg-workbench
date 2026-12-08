"""HDR to SDR on the Qt window: HDR found, converted, and no HDR description left."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from tests.engine.test_hdr import X265_HDR10, _hdr_leftovers, _make

pytestmark = [pytest.mark.qt]


@pytest.fixture(scope="module")
def hdr10(tmp_path_factory):
    return _make(str(tmp_path_factory.mktemp("hdr") / "hdr10.mkv"), "smpte2084", X265_HDR10)


def _load(qt, page, path):
    page.load_file(path)
    qt.wait_for(lambda: page._inspecting is None, 30)


def test_the_page_shows_its_settings(qt):
    qt.open("hdr")
    texts = qt.texts("hdr")
    assert "HDR to SDR" in texts
    assert "CPU - works on any computer" in texts
    assert "CONVERT TO SDR" in texts


@pytest.mark.ffmpeg
def test_an_sdr_video_is_explained(qt, media, outdir):
    page = qt.open("hdr")
    _load(qt, page, media["h264_b"])
    assert "isn't tagged as HDR" in page.kindText
    page.out_row.set(str(outdir / "nope.mp4"))
    page.render()
    page.out_row.set("")
    assert any("isn't tagged as HDR" in m for m in qt.messages("warning"))


@pytest.mark.ffmpeg
def test_hdr10_converted_on_the_cpu(qt, hdr10, outdir):
    page = qt.open("hdr")
    _load(qt, page, hdr10)
    assert "HDR10" in page.kindText and page.kindTone == "ok"
    page.engine_var.set("cpu")
    plain = page.chain()
    page.bright_var.set(10)
    assert page.chain() != plain  # the look is part of the conversion
    page.reset_look()
    assert page.chain() == plain
    assert page.bright_var.get() == 0
    out = str(outdir / "sdr.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.out_row.set("")
    assert not qt.messages("error"), qt.messages("error")
    info = ff.probe(out, use_cache=False)
    v = info.require_video()
    assert (v.color_transfer, v.color_primaries) == ("bt709", "bt709") and not v.is_hdr
    assert info.has_audio and info.duration == pytest.approx(1.5, abs=0.1)
    assert _hdr_leftovers(out) == []
