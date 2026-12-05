"""core/ops/thumbnail.py: a frame of another shape fitted to a platform's size -
black bars, filled (edges cropped) or over a blurred copy of itself."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core import proc
from core.ops import thumbnail as th


def _pixel(path: str, x: int, y: int) -> tuple[int, int, int]:
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-i", path]
    vf = f"crop=1:1:{x}:{y},format=rgb24"
    r = ff.capture([*cmd, "-vf", vf, "-frames:v", "1", "-f", "rawvideo", "-"], text=False)
    assert r.returncode == 0 and len(r.stdout) == 3
    return r.stdout[0], r.stdout[1], r.stdout[2]


def test_each_fit_makes_its_own_filter():
    assert "pad=1080:1920" in th.fit_filter(th.Fit.BARS, 1080, 1920)
    assert "crop=1080:1920" in th.fit_filter(th.Fit.FILL, 1080, 1920)
    blur = th.fit_filter(th.Fit.BLUR, 1080, 1920)
    assert blur.startswith("split[") and "gblur" in blur and "overlay" in blur
    assert th.look_filters(th.Look(), "") == []  # the frame's own size: nothing to fit
    assert th.look_filters(th.Look(size=(640, 360), fit=th.Fit.FILL), "")[0].startswith("scale=")


@pytest.mark.ffmpeg
@pytest.mark.parametrize("fit", list(th.Fit))
def test_a_wide_frame_in_a_tall_picture(tmp_path, media, fit):
    """The top of a 1080x1920 picture of a 16:9 frame: black for bars, the
    picture itself (filled or blurred) otherwise; the adjustments still apply."""
    look = th.Look(size=(1080, 1920), fit=fit, brightness=0.02)
    filters = th.look_filters(look, str(tmp_path))
    out = str(tmp_path / f"thumb_{fit.value}.png")
    args = th.PICTURE_FORMATS["png"].args
    cmd = th.frame_cmd(media["h264"], 2.0, ff.duration_of(media["h264"]), filters, args, out)
    assert proc.run(cmd, timeout=60).ok
    pic = ff.probe(out, use_cache=False).require_video()
    assert (pic.width, pic.height) == (1080, 1920)
    top = _pixel(out, 540, 100)
    if fit is th.Fit.BARS:
        assert max(top) < 20
    else:
        assert max(top) > 40


@pytest.mark.ffmpeg
def test_every_few_seconds_with_a_blurred_background(tmp_path, media):
    filters = th.look_filters(th.Look(size=(1080, 1080), fit=th.Fit.BLUR), str(tmp_path))
    pattern = str(tmp_path / "t_%04d.jpg")
    cmd = th.batch_cmd(media["h264"], 2.0, filters, th.PICTURE_FORMATS["jpg95"].args, pattern)
    assert proc.run(cmd, timeout=60).ok
    assert sorted(p.name for p in tmp_path.glob("t_*.jpg"))[:3] == [
        "t_0001.jpg",
        "t_0002.jpg",
        "t_0003.jpg",
    ]
