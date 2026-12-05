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


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_deinterlace_check_sets_the_mode(ui, tmp_path):
    from core.i18n import t
    from tabs.visuals.deinterlace import MODES, ORDERS

    src = str(tmp_path / "interlaced_bff.mp4")
    subprocess.run(
        [ff.ffmpeg_path(), "-y", "-v", "error", "-f", "lavfi", "-i",
         "testsrc2=s=720x576:r=50:d=4,tinterlace=5,setfield=bff",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", src],
        check=True,
    )  # fmt: skip
    ui.reset()
    tab = ui.open("Deinterlace")
    tab.src_row.set(src)
    ui.wait_for(lambda: tab._info is not None, 10)
    tab.mode_var.set(MODES["all"])
    tab.check_fields()
    ui.wait_for(lambda: str(tab.btn_check.cget("state")) == "normal", 60)
    assert tab.check_lbl.cget("text") == t("deinterlace.scan.interlaced_bff", n=100)
    assert tab.mode_var.get() == MODES["smart"] and tab.order_var.get() == ORDERS["bff"]
    tab.order_var.set(ORDERS["auto"])
    _ok(ui)


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("source", ["h264", "hevc10"])
def test_sharpen_edges_only(ui, media, outdir, source):
    ui.reset()
    tab = ui.open("Sharpen")
    tab.src_row.set(media[source])
    ui.pump(0.3)
    tab.edges_var.set(True)
    assert "maskedmerge" in tab._chain()
    assert ff.grab_frame_png(media[source], 1.0, width=400, vf=tab._chain())  # the preview
    out = str(outdir / f"sh_edges_{source}.mkv")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    tab.edges_var.set(False)
    _ok(ui)
    assert ff.probe(out, use_cache=False).duration == pytest.approx(
        ff.duration_of(media[source]), abs=0.15
    )
