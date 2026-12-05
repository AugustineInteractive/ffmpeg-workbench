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


def mean_rgb(path, at=0.5):
    """The average colour of the frame at *at* s, as (r, g, b)."""
    res = subprocess.run(
        [
            ff.ffmpeg_path(),
            "-v",
            "error",
            "-ss",
            str(at),
            "-i",
            path,
            "-frames:v",
            "1",
            "-vf",
            "scale=1:1:flags=area,format=rgb24",
            "-f",
            "rawvideo",
            "-",
        ],
        capture_output=True,
        check=True,
        timeout=60,
    )
    data = res.stdout
    return data[0], data[1], data[2]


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
