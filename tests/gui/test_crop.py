"""Manual Crop on the Qt window: the box dragged, kept to a shape, found from the
black bars, gliding across the frame."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from tests.gui.cutting_helpers import halves, mean_rgb

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("crop")
    texts = qt.texts("crop")
    assert "Manual Crop" in texts
    assert "Detect black bars" in texts
    assert "Glide to another place as the video plays" in texts
    assert "CROP & EXPORT" in texts


def test_nothing_chosen_says_so(qt):
    page = qt.open("crop")
    page.src_row.set("")
    page.render()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_the_box_is_dragged_and_kept_to_a_shape(qt, media):
    page = qt.open("crop")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    assert page.rect() == (0, 0, 1280, 720)
    page.press(1280, 360)  # the right edge
    page.dragTo(1000, 360)
    page.release()
    assert page.rect() == (0, 0, 1000, 720)
    page.aspect_var.set("1:1")
    x, _y, w, h = page.rect()
    assert w == h == 720 and x == 280
    page.press(640, 360)  # inside: the box moves
    page.dragTo(540, 360)
    page.release()
    assert page.rect()[0] == 180
    page._cw.set(99999)
    page.typed()  # typed numbers are kept inside the picture
    assert page.rect()[2] <= 1280
    page.reset()
    assert page.rect() == (0, 0, 1280, 720) and page.aspect_var.get() == "free"


@pytest.mark.ffmpeg
def test_black_bars_are_found_and_cropped(qt, media, tmp_path):
    boxed = str(tmp_path / "letterboxed.mp4")
    ff.check(
        [ff.ffmpeg_path(), "-y", "-i", media["h264"], "-vf", "scale=1280:536,pad=1280:720:0:92",
         "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "copy", boxed]
    )  # fmt: skip
    page = qt.open("crop")
    page.src_row.set(boxed)
    page.src_row.flush()
    page.detectBars()
    qt.wait_for(lambda: page.rect()[3] < 720, 60)
    _x, y, w, h = page.rect()
    assert (w, h) == (1280, 536) and y == 92
    out = str(tmp_path / "cropped.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error"), qt.messages("error")
    assert ff.probe(out, use_cache=False).require_video().display_size == (1280, 536)


@pytest.mark.ffmpeg
def test_the_crop_glides_across(qt, tmp_path):
    src = halves(tmp_path / "halves.mp4")
    page = qt.open("crop")
    page.src_row.set(src)
    page.src_row.flush()
    page.set_rect(0, 0, 320, 360)  # the red half
    page.pan.on_var.set(True)
    page.pan.which_var.set("end")
    assert page.rect() == (0, 0, 320, 360)  # the end starts where the start is
    page.set_rect(320, 0, 320, 360)  # the end: the blue half
    assert len(page.boxes) == 2  # the start shown as an outline
    page.pan.which_var.set("start")
    assert page.rect() == (0, 0, 320, 360)  # the start kept its place
    out = str(tmp_path / "glide.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error"), qt.messages("error")
    assert ff.probe(out, use_cache=False).require_video().display_size == (320, 360)
    r, _g, b = mean_rgb(out, 0.0)
    assert r > 200 and b < 60, (r, b)
    r, _g, b = mean_rgb(out, 1.9)
    assert b > 200 and r < 60, (r, b)
    page.reset()
    assert not page.pan.on_var.get()
