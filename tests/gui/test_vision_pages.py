"""Background Remover and Beauty & Skin on the Qt window (the Vision pack's
before/after pages): their settings, the presets, the background's choices -
and, with the Vision pack, the preview frames and real renders."""

from __future__ import annotations

import os
import subprocess

import pytest

from core import ffmpeg as ff
from core import packs

pytestmark = [pytest.mark.qt]
needs_pack = pytest.mark.skipif(not packs.available(), reason="the Vision pack is not installed")

FACE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "face_a.jpg")


def test_background_remover_shows_its_settings(qt):
    qt.open("bg_remove")
    texts = qt.texts("bg_remove")
    assert "See-through (for editing - .webm, .mov or .mkv)" in texts
    assert "Match the scene" in texts


def test_the_background_s_choices_follow_what_is_behind(qt, media, tmp_path):
    from gui.pages.visuals.bg_remove import BACKGROUNDS

    page = qt.open("bg_remove")
    page.src_row.set(media["h264"])
    page.out_row.set(str(tmp_path / "h264_720p30_aac_cutout.webm"))
    page.back_var.set(BACKGROUNDS["image"])
    assert page.backKind == "image"
    assert page.out_row.path.endswith(".mp4")  # nothing see-through: an ordinary video
    page.back_var.set(BACKGROUNDS["transparent"])
    assert page.out_row.path.endswith(".webm")


def test_beauty_presets_set_the_sliders(qt):
    page = qt.open("beauty")
    page.preset(page.presets[1])  # Soft
    assert page.amounts["smooth"].get() == 0.6 and page.amounts["glow"].get() == 0.15
    page.amounts["lips"].set(0.5)
    page.preset(page.presets[3])  # Off: the lips too
    assert not any(v.get() for v in page.amounts.values() if v is not page.amounts["texture"])
    page.preset(page.presets[0])


def test_beauty_keeps_its_1_4_setting_names(qt):
    from gui.kit import capture

    page = qt.open("beauty")
    names = capture.variables(page)
    assert "vars[smooth]" in names and "amounts[smooth]" not in names


@pytest.mark.skipif(packs.available(), reason="only without the Vision pack")
def test_without_the_pack_the_page_says_why(qt, media):
    page = qt.open("beauty")
    page.load_file(media["h264"])
    assert qt.messages("error")


@pytest.fixture(scope="module")
def moving_face(tmp_path_factory) -> str:
    out = str(tmp_path_factory.mktemp("vision") / "face_move.mp4")
    graph = (
        "[0]scale=720:800,zoompan=z='1.15':x='iw/2-(iw/zoom/2)+40*sin(on/15)':"
        "y='ih/2-(ih/zoom/2)+20*cos(on/12)':d=1:s=640x720:fps=30,format=yuv420p[v]"
    )
    subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-y", "-loop", "1", "-i", FACE, "-f", "lavfi",
         "-i", "sine=f=300:d=3", "-filter_complex", graph, "-map", "[v]", "-map", "1:a",
         "-t", "3", "-c:v", "libx264", "-preset", "ultrafast", out],
        check=True, timeout=120,
    )  # fmt: skip
    return out


@needs_pack
def test_background_removed(qt, moving_face, tmp_path):
    from gui.pages.visuals.bg_remove import BACKGROUNDS

    page = qt.open("bg_remove")
    page.load_file(moving_face)
    qt.wait_for(lambda: page.compare.view_after.current_image() is not None, 60)
    page.back_var.set(BACKGROUNDS["colour"])
    out = tmp_path / "cut.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.back_var.set(BACKGROUNDS["transparent"])
    assert not qt.messages("error")
    assert ff.probe(str(out), use_cache=False).duration == pytest.approx(3.0, abs=0.2)


@needs_pack
def test_retouched(qt, moving_face, tmp_path):
    page = qt.open("beauty")
    page.load_file(moving_face)
    page.preset(page.presets[1])
    out = tmp_path / "soft.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.preset(page.presets[0])
    assert not qt.messages("error")
    assert os.path.isfile(out)
