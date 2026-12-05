"""1.4.6 additions to the visual tools, through their pages: Green Screen's edge,
Denoise's clean-up, Deinterlace's check, Sharpen's noise guard, Picture-in-Picture's
crop, Privacy Blur's ovals, Text Blurrer's time margin, Animated Zoom's shake and
Transition Studio's cut points - each rendered for real."""

import subprocess

import pytest

from core import ffmpeg as ff


@pytest.fixture(scope="module")
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


def _ok(ui):
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert not ui.dialogs.warnings(), ui.dialogs.warnings()


def _frame(path, at, vf):
    r = subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-ss", str(at), "-i", path, "-frames:v", "1",
         "-vf", vf, "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    )  # fmt: skip
    return r.stdout


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_green_key_shrinks_the_edge(ui, media, outdir):
    from tabs.visuals import green_key

    ui.reset()
    tab = ui.open("Green Screen Keyer")
    tab.src_var.set(media["greenscreen"])
    ui.pump(0.6)
    tab.swatch.set("00FF00")
    tab.bg_mode.set(green_key.BACKGROUNDS["alpha"])
    tab._bg_mode_changed()
    tab.shrink_var.set(3)
    assert tab.keyer().count("erosion") == 3
    out = str(outdir / "keyed_shrunk.mov")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    tab.shrink_var.set(0)
    _ok(ui)
    row = list(_frame(out, 1.0, "alphaextract,crop=8:1:438:300,format=gray"))
    assert row[2] == 0 and row[-1] > 200  # the subject's first 3 columns trimmed off


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_denoise_with_the_cleanups(ui, media, outdir):
    from core.ops import denoise as dn

    ui.reset()
    tab = ui.open("Denoise")
    tab.src_row.set(media["h264"])
    ui.pump(0.3)
    tab.deblock_var.set(True)
    tab.deband_var.set(True)
    chain = tab._chain("hqdn3d")
    assert chain.startswith(dn.DEBLOCK) and chain.endswith(dn.DEBAND)
    out = str(outdir / "dn_clean.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    tab.deblock_var.set(False)
    tab.deband_var.set(False)
    _ok(ui)
    assert ff.probe(out, use_cache=False).duration == pytest.approx(
        ff.duration_of(media["h264"]), abs=0.15
    )
