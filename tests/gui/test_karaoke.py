"""Karaoke Generator on the Qt window."""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("karaoke")
    texts = qt.texts("karaoke")
    assert "Karaoke Generator" in texts and "Install Whisper" in texts
    assert not any(text.startswith("ℹ") for text in texts)


def test_surprise_me_picks_two_different_colours(qt):
    page = qt.open("karaoke")
    for _ in range(5):
        qt.click("karaoke", "Surprise me")
        assert page._col_sung.get() != page._col_unsung.get()
    page._col_unsung.set("Yellow")
    page._col_sung.set("Green")


def test_no_source_is_explained(qt):
    page = qt.open("karaoke")
    page._src_var.set("")
    page.render()
    assert qt.messages("warning")


def test_two_lines_reaches_the_job(qt, media, tmp_path, monkeypatch):
    from gui.pages.audio import karaoke

    page = qt.open("karaoke")
    monkeypatch.setattr(karaoke, "_whisper_ok", lambda: True)
    queued = []
    monkeypatch.setattr(page, "enqueue_render", lambda *a, **kw: queued.append(kw) or "t1")
    page._src_var.set(media["h264"])
    page._out_var.set(str(tmp_path / "karaoke.mp4"))
    page._two_lines.set(True)
    try:
        page.render()
    finally:
        page._two_lines.set(False)
        page.job.done()
    assert not qt.messages("warning") and not qt.messages("error")
    settings = queued[0]["work"].args[2]
    assert settings.two_lines is True and settings.model == "small"


def test_a_bad_font_size_is_explained(qt, media, tmp_path, monkeypatch):
    from gui.pages.audio import karaoke

    page = qt.open("karaoke")
    monkeypatch.setattr(karaoke, "_whisper_ok", lambda: True)
    page._src_var.set(media["h264"])
    page._out_var.set(str(tmp_path / "karaoke.mp4"))
    page._font_size.set("big")
    try:
        page.render()
    finally:
        page._font_size.set("72")
    assert qt.messages("error") and not page.job.busy
