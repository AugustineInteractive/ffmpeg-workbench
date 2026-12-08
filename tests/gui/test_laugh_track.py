"""Laugh Track Remover on the Qt window."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from tests.test_audio_b_146 import levels

pytestmark = [pytest.mark.qt]


def _load(qt, page, path):
    page.src_row.set(path)
    page.src_row.flush()
    qt.pump(0.1)


def test_the_page_shows_both_engines(qt):
    page = qt.open("laugh_track")
    texts = qt.texts("laugh_track")
    assert "Laugh Track Remover" in texts and "AI Stem Separation (Slow, High Quality)" in texts
    assert "REMOVE LAUGH TRACK" in texts
    assert page._ai.status  # checked: ready, or how to install


def test_the_ai_engine_says_how_to_install_it(qt, monkeypatch):
    from gui.pages.audio.laugh_track import engines

    page = qt.open("laugh_track")
    monkeypatch.setattr(engines, "find_separator", lambda: None)
    page._ai.check()
    assert not page._ai.ready and "pip install audio-separator" in page._ai.notes
    monkeypatch.setattr(engines, "find_separator", lambda: "/usr/bin/audio-separator")
    page._ai.check()
    assert page._ai.ready and page._ai.notes == ""


def test_bad_sample_and_band_are_explained(qt, media, tmp_path):
    page = qt.open("laugh_track")
    c = page._classic
    _load(qt, page, media["h264"])
    page._engine_var.set("ffmpeg")
    c.sample_start.set("1")
    c.sample_end.set("0.5")
    try:
        page.render()
        assert qt.messages("warning")
        qt.reset()
        c.sample_end.set("3")
        c.eq.use.set(True)
        c.eq_low.set("4000")
        c.eq_high.set("300")
        page.render()
        assert qt.messages("warning")
    finally:
        c.sample_start.set("")
        c.sample_end.set("")
        c.eq.use.set(False)
        c.eq_low.set("300")
        c.eq_high.set("5000")
    assert not list(tmp_path.iterdir())


@pytest.mark.ffmpeg
def test_the_ffmpeg_engine(qt, media, tmp_path):
    page = qt.open("laugh_track")
    _load(qt, page, media["h264"])
    page._engine_var.set("ffmpeg")
    out = str(tmp_path / "nolaughs.mp4")
    page._out_var.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error") and not qt.messages("warning")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.has_audio


@pytest.mark.ffmpeg
def test_only_between_two_times(qt, media, tmp_path):
    page = qt.open("laugh_track")
    c = page._classic
    _load(qt, page, media["h264"])
    page._export_mode.set("audio")
    c.profile.use.set(False)
    c.eq.use.set(True)
    c.eq_low.set("300")
    c.eq_high.set("600")
    c.eq_depth.set(24)
    c.span_on.set(True)
    c.span.set(2.0, 4.0)
    out = str(tmp_path / "laughs_span.wav")
    page._out_var.set(out)
    try:
        page.render()
        qt.wait_idle()
    finally:
        c.span_on.set(False)
        c.profile.use.set(True)
        c.eq.use.set(False)
        c.eq_depth.set(8)
        c.eq_high.set("5000")
        page._export_mode.set("video")
    assert not qt.messages("error") and not qt.messages("warning")
    lv = levels(out, 0.5)
    untouched = lv[0:4] + lv[9:12]
    assert max(untouched) - min(untouched) < 1.0
    assert all(v < lv[0] - 10 for v in lv[5:8])
