"""1.4.6 additions to the cutting room (the cutting-b tools), driven through their pages."""

import subprocess

import pytest

from core import ffmpeg as ff


def _ok(ui):
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert not ui.dialogs.warnings(), ui.dialogs.warnings()


def _halves(path, left="red", right="blue", seconds=2):
    """A 640x360 clip: one colour on the left half, another on the right."""
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={left}:s=320x360:r=25:d={seconds}",
            "-f",
            "lavfi",
            "-i",
            f"color=c={right}:s=320x360:r=25:d={seconds}",
            "-filter_complex",
            "[0:v][1:v]hstack,format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            str(path),
        ]
    )
    return str(path)


def mean_rgb(path, at: float | None = 0.5):
    """The average colour of the frame at *at* s (None: a picture), as (r, g, b)."""
    res = subprocess.run(
        [
            ff.ffmpeg_path(),
            "-v",
            "error",
            *(["-ss", str(at)] if at is not None else []),  # (-ss 0 loses a JPEG's frame)
            "-i",
            path,
            "-frames:v",
            "1",
            "-vf",
            "scale=4:4:flags=area,format=rgb24",  # (1x1 gives nothing for a JPEG)
            "-f",
            "rawvideo",
            "-",
        ],
        capture_output=True,
        check=True,
        timeout=60,
    )
    data = res.stdout
    assert len(data) == 4 * 4 * 3, path
    return tuple(round(sum(data[c::3]) / 16) for c in range(3))


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize(("across", "red"), [(0, True), (100, False)])
def test_smart_reframe_fixed_place(ui, outdir, tmp_path, across, red):
    src = _halves(tmp_path / "halves.mp4")
    tab = ui.open("Smart Reframe")
    tab.src_var.set(src)
    ui.pump(0.4)
    tab.mode_var.set(tab_modes()["fixed"])
    ui.pump(0.1)
    assert tab.place_row.winfo_manager() == "pack"  # the place sliders show for this mode
    tab.across_var.set(across)
    tab.ow_var.set("180")
    tab.oh_var.set("320")
    try:
        out = str(outdir / f"fixed_{across}.mp4")
        tab.out_row.set(out)
        tab._render()
        ui.wait_idle(120)
        _ok(ui)
        assert ff.probe(out, use_cache=False).require_video().display_size == (180, 320)
        r, _g, b = mean_rgb(out)
        assert (r > 200 and b < 60) if red else (b > 200 and r < 60), (r, b)
    finally:  # the page is shared with later tests: leave it as it was
        tab.mode_var.set(tab_modes()["follow"])
        tab.across_var.set(50)
        tab._ratio_changed()
    ui.pump(0.1)
    assert tab.place_row.winfo_manager() == ""


def tab_modes():
    from tabs.cutting import smart_reframe

    return smart_reframe.MODES


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_manual_crop_glides_across(ui, outdir, tmp_path):
    src = _halves(tmp_path / "halves.mp4")
    tab = ui.open("Manual Crop")
    tab.src_var.set(src)
    ui.pump(0.6)
    tab.set_rect(0, 0, 320, 360)  # the red half
    tab.pan.on_var.set(True)
    tab.pan.which_var.set("end")
    tab.pan._show_which()
    assert tab.rect() == (0, 0, 320, 360)  # the end starts where the start is
    tab.set_rect(320, 0, 320, 360)  # the end: the blue half
    tab.pan.which_var.set("start")
    tab.pan._show_which()
    assert tab.rect() == (0, 0, 320, 360)  # the start kept its place
    out = str(outdir / "glide.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(120)
    _ok(ui)
    assert ff.probe(out, use_cache=False).require_video().display_size == (320, 360)
    r, _g, b = mean_rgb(out, 0.0)
    assert r > 200 and b < 60, (r, b)
    r, _g, b = mean_rgb(out, 1.9)
    assert b > 200 and r < 60, (r, b)
    tab._reset()
    assert not tab.pan.on_var.get()


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_reverser_plays_the_backwards_part_faster(ui, media, outdir):
    tab = ui.open("Video Reverser")
    tab.src_var.set(media["h264"])
    ui.pump(0.4)
    tab.mode_var.set("boomerang")
    tab._mode_changed()
    tab.section.set(0, 2)
    tab.speed_var.set("2")
    try:
        out = str(outdir / "boomerang_fast.mp4")
        tab.out_row.set(out)
        tab._render()
        ui.wait_idle(120)
        _ok(ui)
    finally:  # the page is shared with later tests: leave it as it was
        tab.speed_var.set("1")
        tab.mode_var.set("full")
        tab._mode_changed()
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(3.0, abs=0.1)  # 2 s forwards + 2 s backwards at 2x
    assert info.require_audio().duration == pytest.approx(3.0, abs=0.1)  # the sound kept up
    assert info.require_video().duration == pytest.approx(3.0, abs=0.1)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_freeze_frame_at_several_moments_with_a_flash(ui, media, outdir):
    tab = ui.open("Freeze Frame")
    tab.src_var.set(media["h264"])
    ui.pump(0.6)
    tab.mode_var.set("end")
    tab.at.var.set("1")
    tab._add_moment()
    assert tab.mode_var.get() == "insert"  # several freezes are inserted ones
    tab.at.var.set("3")
    tab._add_moment()
    tab._add_moment()  # the same moment twice counts once
    assert tab.more_var.get() == "1, 3"
    assert "0:01" in tab.more_lbl.cget("text")
    tab.hold_var.set("1")
    tab.flash_var.set(True)
    try:
        out = str(outdir / "freezes.mp4")
        tab.out_row.set(out)
        tab._render()
        ui.wait_idle(120)
        _ok(ui)
    finally:  # the page is shared with later tests: leave it as it was
        tab.more_var.set("")
        tab.flash_var.set(False)
        tab.hold_var.set("2")
    assert tab.more_lbl.cget("text") == t("freeze_frame.no_more_moments")
    dur = ff.duration_of(media["h264"])
    info = ff.probe(out, use_cache=False)
    assert info.require_video().duration == pytest.approx(dur + 2, abs=0.1)  # two 1 s holds
    assert info.require_audio().duration == pytest.approx(dur + 2, abs=0.1)
    assert min(mean_rgb(out, 0.5)) < 200  # not white before the first flash (it once was)
    assert min(mean_rgb(out, 1.0)) > 220  # the flash, as the picture stops
    assert min(mean_rgb(out, 4.0)) > 220  # and again at the second (3 s + the first hold)


def t(key):
    from core.i18n import t as translate

    return translate(key)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_clip_looper_repeats_until_a_length(ui, media, outdir):
    tab = ui.open("Clip Looper")
    tab.src_var.set(media["h264"])
    ui.pump(0.6)
    tab.mode_var.set("simple")
    tab.section.set(1, 2)
    tab.fill_var.set("3.5")
    tab.context_var.set(False)
    try:
        out = str(outdir / "filled.mp4")
        tab.out_row.set(out)
        tab._render()
        ui.wait_idle(120)
        _ok(ui)
    finally:  # the page is shared with later tests: leave it as it was
        tab.fill_var.set("")
        tab.context_var.set(True)
    info = ff.probe(out, use_cache=False)
    assert info.require_video().duration == pytest.approx(3.5, abs=0.1)
    assert info.require_audio().duration == pytest.approx(3.5, abs=0.1)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_sequencer_fades_through_black(ui, media, outdir):
    tab = ui.open("Multi-Clip Sequencer")
    tab._clear()
    assert tab.add_paths([media["h264"], media["h264_b"]]) == 2
    for row in ("0", "1"):
        tab.tree.selection_set(row)
        ui.pump(0.2)
        tab.trim.set(0, 2)
        tab._apply_trim()
    tab.lossless_var.set(True)  # lossless joins can't fade: the choice is greyed out
    assert {str(w.cget("state")) for w in tab.dip_row.winfo_children()} == {"disabled"}
    tab.lossless_var.set(False)
    assert "disabled" not in {str(w.cget("state")) for w in tab.dip_row.winfo_children()}
    tab.dip_var.set(True)
    try:
        out = str(outdir / "dipped.mp4")
        tab.out_row.set(out)
        tab._render()
        ui.wait_idle(120)
        _ok(ui)
    finally:  # the page is shared with later tests: leave it as it was
        tab.dip_var.set(False)
        tab._clear()
    assert ff.probe(out, use_cache=False).duration == pytest.approx(4.0, abs=0.1)
    assert max(mean_rgb(out, 1.98)) < 40  # black at the join
    assert max(mean_rgb(out, 1.0)) > 60  # the picture between joins


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_scene_detector_saves_a_picture_of_each_scene(ui, outdir, tmp_path):
    import os

    clip = str(tmp_path / "two scenes.mp4")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=320x180:r=25:d=2",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=320x180:r=25:d=2",
            "-filter_complex",
            "[0][1]concat=n=2:v=1:a=0,format=yuv420p[v]",
            "-map",
            "[v]",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            clip,
        ]
    )
    tab = ui.open("Scene Detector")
    tab.src_var.set(clip)
    ui.pump(0.6)
    tab._save_stills()  # nothing found yet: says so
    assert ui.dialogs.warnings()
    ui.dialogs.reset()
    tab.dir_var.set(str(outdir))
    tab._detect()
    ui.wait_idle(60)
    assert len(tab.scenes) == 2
    tab._save_stills()
    ui.wait_idle(60)
    _ok(ui)
    folder = os.path.join(outdir, "two scenes stills")
    files = sorted(os.listdir(folder))
    assert files == ["two scenes_scene_001.jpg", "two scenes_scene_002.jpg"]
    r, _g, b = mean_rgb(os.path.join(folder, files[0]), None)
    assert r > 200 and b < 60  # the first scene's picture, not the second's
    r, _g, b = mean_rgb(os.path.join(folder, files[1]), None)
    assert b > 200 and r < 60


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("ext", [".png", ".jpg"])
def test_timeline_saves_the_frame_at_the_playhead(ui, outdir, tmp_path, ext):
    src = _halves(tmp_path / "halves.mp4", seconds=4)
    tab = ui.open("Timeline Editor")
    tab.files.new_project()
    tab.stills.save()  # an empty timeline: says so, asks nothing
    assert ui.dialogs.warnings()
    ui.dialogs.reset()
    tab.edits.place(src, "main")
    tab.canvas.set_playhead(1.5)
    out = str(outdir / f"frame{ext}")
    ui.answer_save_as(out)
    tab.stills.save()
    ui.wait_idle(60)
    ui.pump(0.3)
    _ok(ui)
    assert tab.stills.last == out
    info = ff.probe(out, use_cache=False).require_video()
    assert info.display_size == (
        tab.project.width,
        tab.project.height,
    )  # full size, not the preview's
    r, _g, b = mean_rgb(out, None)
    assert 90 < r < 170 and 90 < b < 170  # the picture: half red, half blue
    tab.files.new_project()
