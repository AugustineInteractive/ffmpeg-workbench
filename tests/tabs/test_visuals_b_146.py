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


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_pip_with_a_cropped_inset(ui, media, outdir):
    ui.reset()
    tab = ui.open("Picture-in-Picture")
    tab.bg_row.set(media["h264_1080p25"])
    tab.fg_row.set(media["vp9"])
    ui.pump(0.4)
    for var, value in zip(tab.crop_vars, ("10", "0", "30", "5"), strict=True):
        var.set(value)
    spec = tab.spec()
    assert spec.crop == (10, 0, 30, 5)
    w, h = spec.inset_size()
    assert w / h < 1.2  # a 16:9 inset with 40% of its width gone is nearly square
    tab.crop_vars[0].set("80")
    with pytest.raises(ValueError):
        tab.spec()  # more than 45% from one side is refused
    tab.crop_vars[0].set("10")
    out = str(outdir / "pip_crop.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    for var in tab.crop_vars:
        var.set("0")
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(ff.duration_of(media["h264_1080p25"]), abs=0.15)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_privacy_blur_oval_region(ui, media, outdir):
    from core.ops.region_blur import Region, Shape
    from tabs.visuals.region_blur import KIND_LABELS

    ui.reset()
    tab = ui.open("Privacy Blur")
    tab.src_row.set(media["h264"])
    ui.pump(0.3)
    tab.regions.clear()
    tab.kind_var.set(KIND_LABELS["box"])
    tab.shape_box.value = Shape.OVAL
    tab._add(Region(0.6, 0.6, 0.3, 0.3))  # as a drag on the picture does
    assert tab.regions[0].shape == "oval" and tab.regions[0].kind == "box"
    tab.shape_box.value = Shape.RECT
    tab._select()  # choosing it shows its own shape again
    assert tab.shape_box.value is Shape.OVAL
    assert tab.step_state()["regions"][0]["shape"] == "oval"
    out = str(outdir / "blur_oval.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    tab.regions.clear()
    tab._relist()
    tab.shape_box.value = Shape.RECT
    tab.kind_var.set(KIND_LABELS["blur"])
    _ok(ui)
    corner = _frame(out, 1.0, "crop=4:4:1146:434,format=gray,scale=1:1")[0]
    middle = _frame(out, 1.0, "crop=4:4:958:538,format=gray,scale=1:1")[0]
    assert corner > 100 and middle < 20


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_text_blurrer_extra_time(ui, media, outdir):
    from tabs.visuals.text_blur.items import Hide

    ui.reset()
    tab = ui.open("Text Blurrer")
    tab.src_var.set(media["h264"])
    ui.wait_for(lambda: tab._info is not None, 10)
    item = {"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.1, "start": 2.0, "end": 3.0,
            "textlike": True, "sure": True, "by_hand": True, "chosen": True}  # fmt: skip
    tab.set_step_state({"items": [item]})
    tab.kind.value = Hide.BOX
    assert [(r.start, r.end) for r in tab._regions()] == [(2.0, 3.0)]
    tab.timing.var.set(0.5)
    assert [(r.start, r.end) for r in tab._regions()] == [(1.5, 3.5)]
    out = str(outdir / "tb_time.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    tab.timing.var.set(0.0)
    tab.kind.value = Hide.BLUR
    tab.set_step_state({"items": []})
    _ok(ui)

    def luma(at):
        return _frame(out, at, "crop=4:4:254:106,format=gray,scale=1:1")[0]

    assert luma(1.2) > 100 and luma(1.7) < 20 and luma(3.3) < 20 and luma(3.8) > 100


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("gpu", [False, True])
def test_animated_zoom_with_shake(ui, media, outdir, monkeypatch, gpu):
    from core import filters as fl
    from tabs.visuals.zoom import MODES

    if gpu and not fl.vulkan_ok():
        pytest.skip("no Vulkan GPU")
    monkeypatch.setattr(fl, "vulkan_ok", lambda: gpu)
    ui.reset()
    tab = ui.open("Animated Zoom")
    tab.src_row.set(media["h264"])
    ui.pump(0.3)
    tab.mode_var.set(MODES["kenburns"])
    tab._mode_changed()
    tab.shake_var.set(5)
    assert "sin(2*PI*" in tab._exprs(6.0)[1]
    out = str(outdir / f"zoom_shake_{gpu}.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    tab.shake_var.set(0)
    tab.mode_var.set(MODES["punch"])
    tab._mode_changed()
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(ff.duration_of(media["h264"]), abs=0.15)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_transition_studio_cut_points(ui, media, outdir):
    ui.reset()
    tab = ui.open("Transition Studio")
    tab.a_row.set(media["h264"])
    tab.b_row.set(media["h264_b"])
    ui.pump(0.3)
    tab.dur_var.set("1.0")
    tab.a_until.set(99.0)  # past the first clip's end
    with pytest.raises(ValueError, match="First clip ends at"):
        tab._settings()
    tab.a_until.set(3.0)
    tab.b_from.set(2.0)
    clips, _t, _curve = tab._settings()
    assert (clips[0].start, clips[0].duration) == (0.0, 3.0) and clips[1].start == 2.0
    out = str(outdir / "trans_cut.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    tab.a_until.set(None)
    tab.b_from.set(None)
    _ok(ui)
    b_left = ff.duration_of(media["h264_b"]) - 2.0
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(3.0 + b_left - 1.0, abs=0.2)
    assert info.has_audio
