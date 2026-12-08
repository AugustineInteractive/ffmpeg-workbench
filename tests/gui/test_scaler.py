"""Resolution Scaler and Framerate Interpolator on the Qt window."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _band_brightness(path: str, crop: str) -> float:
    raw = subprocess.run(
        [
            *(ff.ffmpeg_path(), "-v", "error", "-i", path, "-frames:v", "1"),
            *("-vf", f"crop={crop},format=gray", "-f", "rawvideo", "-"),
        ],
        check=True,
        capture_output=True,
        timeout=60,
    ).stdout
    return sum(raw) / max(1, len(raw))


def _software(page) -> None:
    page.encoder._hw_var.set(page.encoder._hw_choices[1][1])


def test_the_pages_show_their_settings(qt):
    qt.open("scaler")
    assert "SCALE VIDEO" in qt.texts("scaler")
    qt.open("fps_interpolator")
    texts = qt.texts("fps_interpolator")
    assert "CHANGE FRAME RATE" in texts and "Slow motion: play" in texts


@pytest.mark.ffmpeg
def test_a_bad_custom_size_is_explained(qt, media):
    from gui.pages.transcoder.scaler import SIZES

    page = qt.open("scaler")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    page.size_var.set(list(SIZES)[-1])
    assert page.custom
    page.w_var.set("huge")
    page.render()
    page.size_var.set(list(SIZES)[3])
    page.w_var.set("1920")
    assert any("Width" in m for m in qt.messages("warning"))


@pytest.mark.ffmpeg
@pytest.mark.parametrize("shape,dark", [("blur", False), ("pad", True)])
def test_a_wide_video_in_a_square(qt, media, outdir, shape, dark):
    from gui.pages.transcoder.scaler import SHAPES, SIZES

    page = qt.open("scaler")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    _software(page)
    page.size_var.set(list(SIZES)[-1])  # Custom size
    page.w_var.set("720")
    page.h_var.set("720")
    page.shape_var.set(SHAPES[shape])
    assert page.result == "Downscale: 1280×720 → 720×720"
    out = str(outdir / f"square_{shape}.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.size_var.set(list(SIZES)[3])
    page.shape_var.set(SHAPES["fit"])
    assert not qt.messages("error"), qt.messages("error")
    v = ff.probe(out, use_cache=False).require_video()
    assert (v.width, v.height) == (720, 720)
    top = _band_brightness(out, "720:120:0:0")
    assert (top < 24) if dark else (top > 40), top


@pytest.mark.ffmpeg
@pytest.mark.parametrize("slowmo", [False, True])
def test_a_new_frame_rate(qt, media, outdir, slowmo):
    page = qt.open("fps_interpolator")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    _software(page)
    page.fps_var.set("60")
    page.slowmo_var.set(slowmo)
    page.factor_var.set("2")
    out = str(outdir / f"interp_{slowmo}.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle(600)  # motion interpolation: minutes on a small CI machine (as 1.4 allowed)
    page.slowmo_var.set(False)
    page.out_row.set("")
    assert not qt.messages("error"), qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.require_video().fps == pytest.approx(60, abs=0.1)
    assert info.duration == pytest.approx(
        ff.duration_of(media["h264"]) * (2 if slowmo else 1), abs=0.15
    )


@pytest.mark.ffmpeg
def test_a_bad_slow_motion_factor_is_explained(qt, media):
    page = qt.open("fps_interpolator")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    page.slowmo_var.set(True)
    page.factor_var.set("40")
    page.render()
    page.slowmo_var.set(False)
    page.factor_var.set("2")
    assert any("between 1 and 16" in m for m in qt.messages("warning"))


@pytest.mark.ffmpeg
def test_a_variable_rate_made_steady(qt, media, tmp_path):
    from gui.pages.transcoder.fps_interpolator import FPS_METHODS

    src = str(tmp_path / "uneven.mp4")
    subprocess.run(
        [
            *(ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30"),
            *("-t", "4", "-vf", "select='not(between(n,20,45))*not(between(n,70,90))'"),
            *("-fps_mode", "vfr", "-c:v", "libx264", "-pix_fmt", "yuv420p", src),
        ],
        check=True,
        capture_output=True,
        timeout=60,
    )
    page = qt.open("fps_interpolator")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    assert page.steadyText == ""
    page.src_row.set(src)
    page.src_row.flush()
    assert "30" in page.steadyText
    page.slowmo_var.set(True)
    page.make_steady()
    assert page.fps_var.get() == "30" and page.method_var.get() == FPS_METHODS["dup"]
    assert not page.slowmo_var.get()
    out = str(tmp_path / "steady.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.out_row.set("")
    page.fps_var.set("60")
    page.method_var.set(FPS_METHODS["motion"])
    assert not qt.messages("error"), qt.messages("error")
    v = ff.probe(out, use_cache=False).require_video()
    assert v.fps == pytest.approx(30, abs=0.05) and v.r_fps == pytest.approx(30, abs=0.05)
