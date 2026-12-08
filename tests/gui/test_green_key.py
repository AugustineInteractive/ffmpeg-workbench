"""Green Screen Keyer on the Qt window: the key colour found by itself and picked
with the eyedropper, each kind of background, and the matte's edge."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import green_key as gk

pytestmark = [pytest.mark.qt]


def _settle(qt) -> None:
    """The previews the last changes asked for, made (none left running at the end)."""
    qt.pump(0.5)
    qt.wait_idle()


def test_the_page_shows_its_settings(qt):
    qt.open("green_key")
    texts = qt.texts("green_key")
    assert "Chroma key (green / blue screens)" in texts
    assert "Pick from the picture" in texts


def test_a_missing_background_says_so(qt, media):
    page = qt.open("green_key")
    page.src_row.set(media["greenscreen"])
    page.bg_row.set("")
    page.bg_mode.set(page.lists["backgrounds"][0])
    page.render()
    assert qt.messages("warning")


def test_transparent_output_moves_to_mov(qt, media, tmp_path):
    from gui.pages.visuals.green_key import BACKGROUNDS

    page = qt.open("green_key")
    page.out_row.set(str(tmp_path / "x_keyed.mp4"))
    page.bg_mode.set(BACKGROUNDS["alpha"])
    assert page.bgKind == "alpha" and page.out_row.path.endswith("x_keyed.mov")
    page.bg_mode.set(BACKGROUNDS["file"])
    assert page.out_row.path.endswith("x_keyed.mp4")


@pytest.mark.ffmpeg
def test_the_eyedropper_takes_the_colour_clicked(qt, media):
    page = qt.open("green_key")
    page.load_file(media["greenscreen"])
    qt.wait_for(lambda: page._info is not None, 10)
    page.swatch.set("#FF00FF")
    page.eyedrop(5, 5, 640, 360)  # the top-left corner: the green plate
    qt.wait_for(lambda: page.key_colour != "FF00FF", 30)
    assert gk.spill_type(page.key_colour) == "green"


@pytest.mark.ffmpeg
@pytest.mark.parametrize("bg", ["image", "colour", "alpha_mov", "alpha_webm"])
def test_keyed(qt, media, tmp_path, bg):
    from gui.pages.visuals.green_key import BACKGROUNDS

    page = qt.open("green_key")
    page.load_file(media["greenscreen"])
    plate = gk.sample_border_colour(
        media["greenscreen"], ff.duration_of(media["greenscreen"]) * 0.1
    )
    assert plate and gk.spill_type(plate) == "green"
    qt.wait_for(lambda: page.key_colour == plate, 30)  # sampled from the edges by itself
    ext = ".mp4"
    if bg == "image":
        page.bg_mode.set(BACKGROUNDS["file"])
        page.bg_row.set(media["png"])
    elif bg == "colour":
        page.bg_mode.set(BACKGROUNDS["color"])
    else:
        page.bg_mode.set(BACKGROUNDS["alpha"])
        ext = ".mov" if bg == "alpha_mov" else ".webm"
    out = tmp_path / f"keyed_{bg}{ext}"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.bg_mode.set(BACKGROUNDS["file"])
    _settle(qt)
    assert not qt.messages("error") and not qt.messages("warning")
    info = ff.probe(str(out), use_cache=False)
    assert 3.5 <= info.duration <= 4.6
    v = info.require_video()
    if bg == "alpha_mov":
        assert v.pix_fmt.startswith("yuva")


@pytest.mark.ffmpeg
def test_the_edge_is_pulled_in(qt, media, tmp_path):
    from gui.pages.visuals.green_key import BACKGROUNDS

    page = qt.open("green_key")
    page.load_file(media["greenscreen"])
    qt.wait_for(lambda: page._info is not None, 10)
    page.swatch.set("00FF00")
    page.bg_mode.set(BACKGROUNDS["alpha"])
    page.shrink_var.set(3)
    assert page.keyer().count("erosion") == 3
    out = str(tmp_path / "keyed_shrunk.mov")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.shrink_var.set(0)
    page.bg_mode.set(BACKGROUNDS["file"])
    _settle(qt)
    row = subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-ss", "1", "-i", out, "-frames:v", "1",
         "-vf", "alphaextract,crop=8:1:438:300,format=gray", "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    assert row[2] == 0 and row[-1] > 200  # the subject's first 3 columns trimmed off
