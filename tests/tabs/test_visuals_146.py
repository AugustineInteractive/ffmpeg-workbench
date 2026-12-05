"""1.4.6 additions to the first group of visual tools, through the real pages."""

from __future__ import annotations

import os
import subprocess

import pytest

from core import ffmpeg as ff
from core import packs
from tabs.visuals import media_gen

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]


@pytest.fixture(scope="module")
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


@pytest.fixture
def page(ui):
    """Open a tool; afterwards put every setting back, so other tests on the
    same window find the page as they expect it."""
    from tabs.builder.step_mode import variables

    opened = []

    def open_page(name: str):
        tab = ui.open(name)
        opened.append((tab, {n: v.get() for n, v in variables(tab).items()}))
        return tab

    yield open_page
    for tab, saved in opened:
        for name, var in variables(tab).items():
            if name in saved:
                var.set(saved[name])
        for hook in ("_method_changed", "_pattern_changed", "_look_changed"):
            if hasattr(tab, hook):
                getattr(tab, hook)()


def _no_errors(ui):
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert not ui.dialogs.warnings(), ui.dialogs.warnings()


def test_media_generator_sync_test_with_timecode(ui, page, outdir):
    ui.reset()
    tab = page("Media Generator")
    tab.pattern_var.set(media_gen.PATTERNS["sync"])
    tab._pattern_changed()
    assert tab.audio() == "beeps"  # the sync pattern brings its beeps
    assert tab.timecode_chk.winfo_manager() == "grid"
    tab.timecode_var.set(True)
    tab.size_var.set("1280×720 (HD)")
    tab.dur_var.set("3")
    out = str(outdir / "sync.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _no_errors(ui)
    ui.assert_media(out, video=True, audio=True, min_duration=2.9, max_duration=3.1)
    tab.pattern_var.set(media_gen.PATTERNS["none"])
    tab._pattern_changed()
    assert tab.timecode_chk.winfo_manager() == ""  # no picture, no timecode


def test_speed_lines_from_the_distort_page(ui, media, outdir):
    ui.reset()
    tab = ui.open("Special Effects")
    lab = tab.labs["distort"]
    lab.master.select(lab)
    lab.load(media["h264"])
    lab.choose("speed_lines")
    lab.set_value("cx", 30)
    lab.set_value("colour", "#000000")
    assert lab.values()["cx"] == 30 and lab.values()["colour"] == "#000000"
    assert "lutrgb=r=0:g=0:b=0" in lab.preview_chain()
    out = str(outdir / "speed_lines.mp4")
    lab.out_row.set(out)
    lab.render()
    ui.wait_idle(240)
    _no_errors(ui)
    ui.assert_media(out, video=True, audio=True, min_duration=3.5)


def test_lut_converts_first_then_adds_the_look(ui, page, media, outdir, tmp_path):
    ui.reset()
    tab = page("LUT Applicator")
    tab.src_var.set(media["h264"])
    ui.pump(0.6)
    tab.look_var.set("Warm film")
    tab._look_changed()
    tab.first_row.set(str(tmp_path / "missing.cube"))
    tab.out_row.set(str(outdir / "never.mp4"))
    tab._render()
    assert ui.dialogs.warnings()  # a first LUT that isn't there is said, not skipped
    ui.reset()
    tab.first_row.set(media["cube"])
    tab.intensity_var.set(0.7)
    assert tab.chain().startswith("[in]lut3d=")  # the conversion comes first
    out = str(outdir / "converted_then_warm.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _no_errors(ui)
    ui.assert_media(out, video=True, audio=True, min_duration=3.5)


def test_colour_corrector_auto_fix_then_reset(ui, page, media, outdir):
    from core.ops import color_correct as cc

    ui.reset()
    tab = page("Basic Color Corrector")
    tab.src_var.set(media["h264"])
    ui.pump(0.6)
    tab.auto_levels.set(tab.auto_levels.cget("values")[2])
    tab.auto_levels.event_generate("<<ComboboxSelected>>")
    tab.auto_wb_var.set(True)
    tab.vars["saturation"].set(1.3)
    assert tab.auto_levels.value is cc.AutoLevels.COLOUR
    assert tab.chain().startswith("grayworld,normalize=") and "saturation=1.300" in tab.chain()
    out = str(outdir / "auto_fixed.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _no_errors(ui)
    ui.assert_media(out, video=True, audio=True, min_duration=3.5)
    tab._reset_all()
    assert tab.chain() == "" and not tab.auto_wb_var.get()


def test_colour_match_by_whole_histogram(ui, page, media, outdir):
    from core.ops import color_match as cm

    ui.reset()
    tab = page("Colour Match")
    tab.src_var.set(media["h264"])
    ui.pump(0.6)
    tab.ref_row.set(media["hevc10"])
    ui.pump(0.6)
    tab.method.set(tab.method.cget("values")[1])
    tab.method.event_generate("<<ComboboxSelected>>")
    assert tab.method.value is cm.Method.HISTOGRAM
    assert str(tab.contrast_box.cget("state")) == "disabled"  # only means something for spread
    tab._analyse()
    ui.wait_for(lambda: tab._current_stats() is not None, 120)
    assert tab.current_filter().startswith("lut1d=")
    tab.ch_vars["B"].set(False)
    tab.strength_var.set(0.5)
    out = str(outdir / "matched_histogram.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _no_errors(ui)
    ui.assert_media(out, video=True, min_duration=3.5)


def test_scopes_check_the_whole_video_and_jump_to_a_problem(ui, page, tmp_path):
    import subprocess

    from core import ffmpeg as ff
    from core.ops import scopes as sc

    src = str(tmp_path / "dark_middle.mp4")
    size = "size=320x180:rate=25:duration=2"
    graph = (
        f"testsrc2={size}[a];color=c=0x101010:{size}[b];testsrc2={size}[c];"
        "[a][b][c]concat=n=3:v=1:a=0[v]"
    )
    subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-filter_complex", graph, "-map", "[v]", src],
        check=True,
        timeout=120,
    )
    ui.reset()
    tab = page("Video Scopes")
    tab.src_var.set(src)
    ui.pump(0.6)
    tab.check.toggle()
    assert tab.check.running
    ui.wait_for(lambda: not tab.check.running, 120)
    _no_errors(ui)
    assert [(f.issue, round(f.start)) for f in tab.check.findings] == [(sc.Issue.DARK, 2)]
    assert tab.check.listbox.size() == 1
    tab.check.listbox.selection_set(0)
    tab.check.listbox.event_generate("<<ListboxSelect>>")
    ui.pump(0.2)
    assert float(tab.pos_var.get()) == pytest.approx(2.0, abs=0.01)  # the scopes went there


@pytest.mark.parametrize("mode", ["constant", "ramp"])
def test_speed_ramper_makes_it_last_exactly(ui, page, media, outdir, mode):
    from core import ffmpeg as ff
    from core.ops import speed_ramp as sr_ops

    ui.reset()
    tab = page("Speed Ramper")
    tab.src_var.set(media["h264"])
    ui.pump(0.6)
    tab.mode_var.set(mode)
    tab._on_mode()
    if mode == "ramp":
        tab.preset_var.set("Slow-mo in the middle")
        tab._apply_preset()
    tab.fit.length_var.set("nonsense")
    assert not tab.fit.fit() and ui.dialogs.warnings()
    ui.reset()
    tab.fit.length_var.set("0.05")  # would need far more than 16x
    assert not tab.fit.fit() and ui.dialogs.warnings()
    ui.reset()
    tab.fit.length_var.set("2.5")
    assert tab.fit.fit()
    if mode == "ramp":
        pts = sr_ops.normalise_points(tab.parsed_points(), tab.duration)
        assert sr_ops.output_duration(pts) == pytest.approx(2.5, abs=1e-3)
    else:
        assert tab.speed_var.get() == pytest.approx(tab.duration / 2.5)
    out = str(outdir / f"fit_{mode}.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _no_errors(ui)
    info = ff.probe(out, use_cache=False)
    assert info.require_video().duration == pytest.approx(2.5, abs=0.12)


def test_deshaker_second_try_skips_the_analysis(ui, page, media, outdir, tmp_path):
    import shutil

    src = str(tmp_path / "shaky.mp4")
    shutil.copyfile(media["h264"], src)  # a file of its own: nothing analysed yet
    ui.reset()
    tab = page("Deshaker")
    tab.src_var.set(src)
    ui.pump(0.6)
    first = str(outdir / "steady_1.mp4")
    tab.out_row.set(first)
    tab._render()
    ui.wait_idle(300)
    _no_errors(ui)
    log = ui.console_text(tab)
    assert "vidstabdetect" in log and "Re-using" not in log
    tab.console.config(state="normal")
    tab.console.delete("1.0", "end")
    tab.smooth_var.set(40)  # only pass 2 changes
    second = str(outdir / "steady_2.mp4")
    tab.out_row.set(second)
    tab._render()
    ui.wait_idle(300)
    _no_errors(ui)
    assert "re-using" in tab.status_lbl.cget("text").lower()
    log = ui.console_text(tab)
    assert "Re-using" in log and "vidstabdetect" not in log
    ui.assert_media(second, video=True, audio=True, min_duration=3.5)


# ── the Vision pack's tools ──────────────────────────────────────────────────

FACE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "face_a.jpg")
needs_vision = pytest.mark.skipif(not packs.available(), reason="the Vision pack is not installed")


@pytest.fixture(scope="module")
def still_face(tmp_path_factory) -> str:
    """One second of a still portrait (the face fills the middle)."""
    out = str(tmp_path_factory.mktemp("vision146") / "face.mp4")
    subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-y", "-loop", "1", "-i", FACE, "-t", "1", "-r", "10",
         "-vf", "scale=360:-2,format=yuv420p", "-c:v", "libx264", "-preset", "ultrafast", out],
        check=True, timeout=120,
    )  # fmt: skip
    return out


def _middle_and_corner(path: str) -> tuple[bytes, bytes]:
    """The RGB of the middle pixel and of one near the top-left corner, half-way through."""
    raw = subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-ss", "0.5", "-i", path, "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True, timeout=60,
    ).stdout  # fmt: skip
    info = ff.probe(path, use_cache=False).require_video()
    w, h = info.width, info.height

    def at(x: int, y: int) -> bytes:
        return raw[(y * w + x) * 3 : (y * w + x) * 3 + 3]

    return at(w // 2, h // 2), at(4, 4)


@needs_vision
def test_background_remover_saves_the_mask_alone(ui, page, still_face, outdir):
    from tabs.visuals.bg_remove import BACKGROUNDS

    ui.reset()
    tab = page("Background Remover")
    tab.load_file(still_face)
    tab.back_var.set(BACKGROUNDS["mask"])
    tab._background_changed()
    assert tab.settings().background == "mask"
    assert tab.suggest().endswith(".mp4")  # a plain video, not a see-through one
    out = str(outdir / "matte.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(300)
    _no_errors(ui)
    middle, corner = _middle_and_corner(out)
    assert min(middle) > 200 and max(corner) < 40  # white subject, black background


@needs_vision
def test_beauty_lip_colour_and_texture(ui, page, still_face, outdir):
    from tabs.visuals.beauty import PRESETS

    ui.reset()
    tab = page("Beauty & Skin")
    tab.load_file(still_face)
    tab.vars["lips"].set(0.6)
    tab.vars["texture"].set(0.9)
    tab.lip_colour.set("#a0204a")
    look = tab.settings()
    assert (look.lips, look.texture, look.lip_colour.lower()) == (0.6, 0.9, "#a0204a")
    out = str(outdir / "lips.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(300)
    _no_errors(ui)
    ui.assert_media(out, video=True, min_duration=0.9)
    tab._preset(PRESETS.label("Natural"))
    assert tab.settings().lips == 0.6  # a preset leaves the lips alone...
    tab._preset(PRESETS.label("Off"))
    assert tab.settings().nothing  # ...but Off turns everything off
