"""Image Watermark on the Qt window: a logo placed, timed, see-through, moving."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import image_watermark as iw

pytestmark = [pytest.mark.qt]


def _still(path, colour, extra=()):
    ff.check(
        [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", colour, *extra, "-frames:v", "1", path]
    )
    return path


@pytest.fixture
def logo(tmp_path):
    return _still(str(tmp_path / "logo.png"), "color=c=red@0.5:s=300x120,format=rgba")


def _page(qt):
    from gui.pages.social import image_watermark

    return qt.open("image_watermark"), image_watermark


def test_the_page_shows_its_settings(qt):
    qt.open("image_watermark")
    texts = qt.texts("image_watermark")
    assert "Image Watermark" in texts
    assert "White (a logo on white)" in texts


def test_no_logo_is_explained(qt, media, tmp_path):
    page, _mod = _page(qt)
    page.src_row.set(media["h264"])
    page.logo_row.set("")
    page.out_row.set(str(tmp_path / "never.mp4"))
    page.render()
    assert qt.messages("warning")
    qt.pump(0.6)


@pytest.mark.ffmpeg
def test_clicking_the_picture_places_the_logo_there(qt, media, logo):
    page, mod = _page(qt)
    page.load_file(media["h264"])
    page.logo_row.set(logo)
    qt.wait_for(lambda: page.video["w"] > 0, 10)
    page.placeAt(0.5, 0.5)
    assert page.place_var.get() == mod.POSITION_LABELS["custom"]
    assert (page.cx_var.get(), page.cy_var.get()) == ("50", "50")
    page.placeAt(1.0, 0.0)  # as far right and up as it goes
    assert (page.cx_var.get(), page.cy_var.get()) == ("100", "0")
    qt.wait_for(lambda: "movie=" in page.compare.view_after._vf, 5)
    page.place_var.set(mod.POSITION_LABELS["br"])


@pytest.mark.ffmpeg
def test_logo_shown_for_a_while(qt, media, logo, tmp_path):
    page, _mod = _page(qt)
    page.src_row.set(media["h264"])
    page.logo_row.set(logo)
    page.window.set(1, 3)
    assert page.window_var.get()  # choosing times means "only from"
    out = tmp_path / "logo.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.window_var.set(False)
    assert not qt.messages("error")
    info = ff.probe(str(out), use_cache=False)
    assert info.duration == pytest.approx(ff.duration_of(media["h264"]), abs=0.1)


def _grey_at(path, x, y):
    cmd = [ff.ffmpeg_path(), "-v", "error", "-ss", "0.5", "-i", path, "-frames:v", "1"]
    cmd += ["-vf", f"crop=4:4:{x}:{y},format=gray", "-f", "rawvideo", "-"]
    data = subprocess.run(cmd, capture_output=True, check=True, timeout=60).stdout
    return sum(data) / len(data)


@pytest.mark.ffmpeg
def test_white_background_made_see_through(qt, tmp_path):
    dark = str(tmp_path / "dark.mp4")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=0x101010:s=640x360:d=2",
            "-pix_fmt",
            "yuv420p",
            dark,
        ]
    )
    jpg = _still(
        str(tmp_path / "logo.jpg"),
        "color=c=white:s=200x200",
        ["-vf", "drawbox=x=60:y=60:w=80:h=80:c=red:t=fill"],
    )
    page, _mod = _page(qt)
    page.src_row.set(dark)
    page.logo_row.set(jpg)
    page.place_var.set(iw.POSITIONS["c"].label)
    page.size_var.set(50)
    page.opacity_var.set(1.0)
    seen = {}
    for clear in ("", "white"):
        page.clear_var.set(clear)
        out = str(tmp_path / f"logo_{clear or 'kept'}.mp4")
        page.out_row.set(out)
        page.render()
        qt.wait_idle()
        seen[clear] = (_grey_at(out, 180, 40), _grey_at(out, 318, 178))
    page.clear_var.set("")
    page.size_var.set(15)
    page.opacity_var.set(0.85)
    page.place_var.set(iw.POSITIONS["br"].label)
    assert not qt.messages("error")
    assert seen[""][0] > 200
    assert seen["white"][0] < 40
    assert seen["white"][1] == pytest.approx(seen[""][1], abs=12)


@pytest.mark.ffmpeg
def test_moved_by_keyframes(qt, media, tmp_path):
    from core import keyframes as kf

    logo = _still(str(tmp_path / "kf_logo.png"), "color=c=red:s=300x120")
    page, _mod = _page(qt)
    page.load_file(media["h264"])
    page.logo_row.set(logo)
    qt.wait_for(lambda: page.video["w"] > 0, 10)
    page.motion.on_var.set(True)
    assert len(page.motion.key_list) == 1 and page.motion.key_list[0].x > 50  # bottom right
    page.motion.set_keys([kf.Key(0, 20, 20, 80, 0, 1.0), kf.Key(3, 80, 70, 150, 30, 0.6)])
    g = page.graph(ff.probe(media["h264"]))
    assert "rotate=" in g and "eval=frame" in g
    out = tmp_path / "logo_kf.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.motion.on_var.set(False)
    page.motion.key_list = []
    assert not qt.messages("error")
    assert ff.probe(str(out), use_cache=False).has_video
