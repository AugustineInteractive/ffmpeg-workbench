"""WebM Maker on the Qt window: Simple profiles and Advanced (AV1, size or quality)."""

from __future__ import annotations

import os

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _open(qt, src=None):
    page = qt.open("webm_maker")
    page.set_mode("simple")
    if src:
        page.src_row.set(src)
        page.src_row.flush()
        # this file's own facts (an earlier test's file may still be the one read)
        qt.wait_for(lambda: page.loaded.path == src and page.loaded.duration > 0, 30)
    return page


def test_the_page_shows_its_settings(qt):
    page = _open(qt)
    texts = qt.texts("webm_maker")
    assert "WebM Maker" in texts
    assert "Prioritize audio quality (music mode)" in texts
    assert page.buttonText == "ENCODE (Simple)"
    page.set_mode("advanced")
    assert page.buttonText == "ENCODE (Advanced)"
    page.set_mode("simple")


def test_nothing_chosen_says_so(qt):
    page = _open(qt)
    page.src_row.set("")
    page.render()
    assert "Load a source file first." in qt.messages("warning")


@pytest.mark.ffmpeg
def test_the_source_is_read(qt, media):
    page = _open(qt, media["h264"])
    assert "1280×720" in page.sourceInfo and not page.sourceBad
    assert page.res.w.var.get() == 1280 and page.res.h.var.get() == 720
    assert "Estimated:" in page.simple.estimate and "kbps" in page.simple.estimate
    assert page.out_row.path.endswith(".webm")


@pytest.mark.ffmpeg
def test_the_size_keeps_the_shape_when_locked(qt, media):
    page = _open(qt, media["h264"])
    page.res.use_source.set(False)
    assert page.res.lock.get()
    page.res.slide_w(641)
    assert (page.res.w.var.get(), page.res.h.var.get()) == (642, 362)
    page.res.h.typed.set("360")
    page.res.typed_h()
    assert page.res.w.var.get() == 640
    assert page.res.size() == (640, 360)
    page.res.use_source.set(True)
    assert page.res.size() is None


@pytest.mark.ffmpeg
def test_no_size_limit_shows_the_quality_of_the_preset(qt, media):
    page = _open(qt, media["h264"])
    page.target.quality.set(page.target.lists["qualities"][1])
    page.target.limit_on.set(False)
    assert page.target.crf.get() == 18
    page.target.limit_on.set(True)
    page.target.quality.set(page.target.lists["qualities"][3])


@pytest.mark.ffmpeg
def test_simple(qt, media, tmp_path):
    page = _open(qt, media["h264"])
    page.simple.trim.set(0, 2)
    out = tmp_path / "simple.webm"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.simple.trim.set(0, None)
    assert not qt.messages("error")
    info = ff.probe(str(out), use_cache=False)
    assert info.require_video().codec == "vp9"
    assert info.duration == pytest.approx(2.0, abs=0.2)
    assert page.vars["status_var"].get().startswith("✅")


@pytest.mark.ffmpeg
@pytest.mark.parametrize("limited", [True, False])
def test_av1(qt, media, tmp_path, limited):
    page = _open(qt, media["h264"])
    page.set_mode("advanced")
    page.codec.codec.set("AV1")
    page.target.limit_on.set(limited)
    page.target.size_mb.set("0.25")
    out = tmp_path / f"av1_{limited}.webm"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.codec.codec.set("VP9")
    page.target.limit_on.set(True)
    page.target.size_mb.set("8")
    page.set_mode("simple")
    assert not qt.messages("error")
    info = ff.probe(str(out), use_cache=False)
    assert info.require_video().codec == "av1" and info.require_audio().codec == "opus"
    if limited:
        assert os.path.getsize(out) <= 0.25 * 1024 * 1024


@pytest.mark.ffmpeg
def test_a_trim_past_the_end_is_explained(qt, media, tmp_path):
    page = _open(qt, media["h264"])
    page.set_mode("advanced")
    page.trim.set(100, None)
    page.out_row.set(str(tmp_path / "never.webm"))
    page.render()
    page.trim.set(0, None)
    page.set_mode("simple")
    assert qt.messages("error")
    assert not page.job.busy
