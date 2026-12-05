"""WebM Maker end to end: Simple profile and Advanced size cap are honoured."""

import os

import pytest

from core import ffmpeg as ff


@pytest.fixture(scope="module")
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


def _ok(ui):
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert not ui.dialogs.warnings(), ui.dialogs.warnings()


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_simple_profile_fits(ui, media, outdir):
    ui.reset()
    tab = ui.open("WebM Maker")
    tab.src_var.set(media["h264_1080p25"])
    ui.wait_for(lambda: tab.loaded.duration > 0, 30)
    tab.notebook.select(0)
    tab.simple.profile.set("4mb_audio")
    tab.simple.update_estimate()
    assert "kbps video" in tab.simple._estimate.cget("text")
    out = str(outdir / "simple.webm")
    tab.out_row.set(out)
    tab._start_render()
    ui.wait_idle(300)
    _ok(ui)
    assert os.path.getsize(out) <= 4 * 1024 * 1024
    info = ff.probe(out, use_cache=False)
    assert info.require_video().codec == "vp9" and info.require_audio().codec == "opus"


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_simple_rejects_too_long(ui, media, outdir):
    ui.reset()
    tab = ui.open("WebM Maker")
    tab.src_var.set(media["h264"])
    ui.wait_for(lambda: tab.loaded.duration > 0, 30)
    tab.notebook.select(0)
    tab.simple.trim.start.var.set("5.5")  # leaves < 2 s
    tab.out_row.set(str(outdir / "short.webm"))
    tab._start_render()
    ui.pump(0.3)
    assert any("too short" in e[2] for e in ui.dialogs.errors())


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_advanced_tiny_cap_is_enforced(ui, media, outdir):
    ui.reset()
    tab = ui.open("WebM Maker")
    tab.src_var.set(media["h264_1080p25"])
    ui.wait_for(lambda: tab.loaded.duration > 0, 30)
    tab.notebook.select(1)
    tab.target.size_mb.set("0.3")
    tab.target.quality.set(tab.target.quality.get())
    out = str(outdir / "advanced.webm")
    tab.out_row.set(out)
    tab._start_render()
    ui.wait_idle(300)
    _ok(ui)
    assert os.path.getsize(out) <= 0.3 * 1024 * 1024
