"""Smart Reframe on the Qt window: the window placed by hand, and tracked."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from tests.gui.cutting_helpers import halves, mean_rgb

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    page = qt.open("smart_reframe")
    texts = qt.texts("smart_reframe")
    assert "Smart Reframe" in texts
    assert "REFRAME" in texts
    page.ratio_var.set(page.ratioChoices[1])  # 1:1
    assert (page.ow_var.get(), page.oh_var.get()) == ("1080", "1080")
    page.ratio_var.set(page.ratioChoices[0])


def test_a_bad_size_is_explained(qt, media):
    page = qt.open("smart_reframe")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    page.ow_var.set("lots")
    page.render()
    assert qt.messages("warning")
    page.ow_var.set("1080")
    qt.pump(0.5)  # the source box settles (its own timer) before the test ends


@pytest.mark.ffmpeg
@pytest.mark.parametrize(("across", "red"), [(0, True), (100, False)])
def test_a_fixed_place(qt, tmp_path, across, red):
    src = halves(tmp_path / "halves.mp4")
    page = qt.open("smart_reframe")
    page.src_row.set(src)
    page.src_row.flush()
    page.mode_var.set(page.modeChoices[3])  # fixed - you choose where
    assert page.fixedPlace and page.boxes
    page.across_var.set(across)
    page.ow_var.set("180")
    page.oh_var.set("320")
    out = str(tmp_path / f"fixed_{across}.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.mode_var.set(page.modeChoices[0])
    page.across_var.set(50)
    page.ratio_var.set(page.ratioChoices[1])
    page.ratio_var.set(page.ratioChoices[0])
    assert not qt.messages("error"), qt.messages("error")
    assert ff.probe(out, use_cache=False).require_video().display_size == (180, 320)
    r, _g, b = mean_rgb(out)
    assert (r > 200 and b < 60) if red else (b > 200 and r < 60), (r, b)


@pytest.mark.ffmpeg
def test_the_window_is_dragged_into_place(qt, tmp_path):
    src = halves(tmp_path / "halves.mp4")
    page = qt.open("smart_reframe")
    page.src_row.set(src)
    page.src_row.flush()
    page.mode_var.set(page.modeChoices[3])
    box = page.boxes[0]
    page.press(box["x"] + box["w"] / 2, 180)
    page.dragTo(box["x"] + box["w"] / 2 - 1000, 180)
    page.release()
    assert page.across_var.get() == 0
    page.mode_var.set(page.modeChoices[0])
    page.across_var.set(50)


@pytest.mark.ffmpeg
def test_tracking(qt, media, tmp_path):
    page = qt.open("smart_reframe")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    out = str(tmp_path / "vertical.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    info = ff.probe(out, use_cache=False)
    assert info.require_video().display_size == (1080, 1920)
    assert info.duration == pytest.approx(ff.duration_of(media["h264"]), abs=0.1)
