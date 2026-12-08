"""Frame Extractor on the Qt window: a still, a frame every second, scene starts,
a contact sheet, the sharpest frame nearby; the slider and the time field agree."""

from __future__ import annotations

import os
import subprocess

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _no_errors(qt):
    assert not qt.messages("error"), qt.messages("error")
    assert not qt.messages("warning"), qt.messages("warning")


def test_the_page_shows_its_settings(qt):
    qt.open("frame_extractor")
    texts = qt.texts("frame_extractor")
    for want in ("This frame", "Every N seconds", "Scene starts", "Contact sheet"):
        assert want in texts
    assert "The sharpest frame nearby" in texts


def test_nothing_chosen_and_bad_numbers_say_so(qt, media, outdir):
    page = qt.open("frame_extractor")
    page.src_row.set("")
    page.render()
    assert qt.messages("warning")
    qt.reset()
    page.load_file(media["h264"])
    page.dir_var.set(str(outdir))
    page.mode_var.set("sheet")
    page.cols_var.set("many")
    page.render()
    assert any("Columns" in m for m in qt.messages("warning"))
    page.cols_var.set("5")
    page.mode_var.set("single")


@pytest.mark.ffmpeg
def test_the_slider_and_the_time_field_follow_each_other(qt, media):
    page = qt.open("frame_extractor")
    page.load_file(media["h264"])
    page.pos_var.set(2.0)
    assert page.moment.seconds() == pytest.approx(2.0)
    page.moment.var.set("3.5")
    assert page.pos_var.get() == pytest.approx(3.5)
    assert page.moment.text == "3.5"  # what was typed stays as typed
    page.stepBy(1, 0)
    assert page.pos_var.get() == pytest.approx(3.5 + 1 / 30, abs=0.001)
    page.stepBy(0, -1)
    assert page.pos_var.get() == pytest.approx(2.5 + 1 / 30, abs=0.001)
    qt.wait_for(lambda: page.preview.current_image() is not None, 30)


@pytest.mark.ffmpeg
@pytest.mark.parametrize(
    "mode,fmt", [("single", "jpg"), ("interval", "png"), ("scenes", "webp"), ("sheet", "jpg")]
)
def test_frame_extractor(qt, media, outdir, mode, fmt):
    from gui.pages.social.frame_extractor import FORMATS

    page = qt.open("frame_extractor")
    page.load_file(media["nasty"])
    folder = outdir / f"frames_{mode}"
    page.dir_var.set(str(folder))
    page.mode_var.set(mode)
    page.fmt_var.set(FORMATS[fmt])
    if mode == "single":
        page.moment.var.set("1.5")
    if mode == "interval":
        page.every_var.set("1")
    page.render()
    qt.wait_idle(240)
    _no_errors(qt)
    files = [os.path.join(dp, f) for dp, _d, fs in os.walk(folder) for f in fs]
    assert files, "nothing extracted"
    assert all(f.endswith("." + fmt) for f in files)
    if mode == "interval":  # one frame per second of the clip
        assert abs(len(files) - round(ff.duration_of(media["nasty"]))) <= 1
    if mode == "scenes":
        assert any("scene_0001" in f for f in files)  # the first scene is always kept
    if mode == "sheet":
        assert len(files) == 1 and os.path.getsize(files[0]) > 10000
    page.mode_var.set("single")
    page.fmt_var.set(FORMATS["png"])


def _grey_small(path, at=None):
    pre = ["-ss", f"{at:.3f}"] if at is not None else []
    cmd = [ff.ffmpeg_path(), "-v", "error", *pre, "-i", path, "-frames:v", "1"]
    cmd += ["-vf", "scale=64:36,format=gray", "-f", "rawvideo", "-"]
    return subprocess.run(cmd, capture_output=True, check=True, timeout=60).stdout


def _diff(a, b):
    return sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a)


@pytest.mark.ffmpeg
def test_the_sharpest_frame_nearby(qt, outdir, tmp_path):
    clip = str(tmp_path / "blurry.mp4")  # 25 fps, blurred except the frame at 1.20 s
    blur = "gblur=sigma=10:enable='not(between(t,1.19,1.21))'"
    ff.check(
        [
            *[ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=3"],
            *["-vf", blur, "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", clip],
        ]
    )
    page = qt.open("frame_extractor")
    page.load_file(clip)
    page.mode_var.set("single")
    page.moment.set(1.0)
    page.sharp_var.set(True)
    folder = outdir / "stills"
    page.dir_var.set(str(folder))
    page.render()
    qt.wait_idle(120)
    page.sharp_var.set(False)
    _no_errors(qt)
    saved = [str(p) for p in folder.iterdir() if p.suffix == ".png"]
    assert len(saved) == 1 and not any(".part" in p for p in saved)
    got = _grey_small(saved[0])
    assert _diff(got, _grey_small(clip, 1.2)) < _diff(got, _grey_small(clip, 1.0)) / 2
