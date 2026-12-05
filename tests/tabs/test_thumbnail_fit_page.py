"""Thumbnail Maker: how a frame of another shape fills the size, on the page."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core.ops import thumbnail as th

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]


def _pixel(path: str, x: int, y: int) -> tuple[int, int, int]:
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-i", path]
    vf = f"crop=1:1:{x}:{y},format=rgb24"
    r = ff.capture([*cmd, "-vf", vf, "-frames:v", "1", "-f", "rawvideo", "-"], text=False)
    assert r.returncode == 0 and len(r.stdout) == 3
    return r.stdout[0], r.stdout[1], r.stdout[2]


@pytest.mark.parametrize("fit", [th.Fit.FILL, th.Fit.BLUR])
def test_a_vertical_thumbnail_without_black_bars(ui, media, outdir, fit):
    ui.reset()
    tab = ui.open("Thumbnail Maker")
    tab._src_var.set(media["h264"])
    ui.wait_for(lambda: tab.file_path == media["h264"], 10)
    tab._size.var.set("vertical")
    tab._size.fit.value = fit
    tab._size.fit.event_generate("<<ComboboxSelected>>")
    ui.wait_for(lambda: tab._preview_job is None, 10)
    vf = ",".join(tab._build_vf())  # what the preview shows the frame through
    png = ff.grab_frame_png(media["h264"], 2.0, width=320, height=180, vf=vf)
    assert png is not None and png.startswith(b"\x89PNG")
    tab._frame.var.set(2.0)
    tab._fmt_var.set("png")
    out = str(outdir / f"vertical_{fit.value}.png")
    tab._out_var.set(out)
    tab._render()
    ui.wait_idle(60)
    assert not ui.dialogs.errors() and not ui.dialogs.warnings()
    pic = ff.probe(out, use_cache=False).require_video()
    assert (pic.width, pic.height) == (1080, 1920)
    assert max(_pixel(out, 540, 100)) > 40  # a picture at the top, not a black bar
