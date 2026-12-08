"""Scene Detector on the Qt window: the cuts found, a picture of each scene, the
scenes split into files and listed."""

from __future__ import annotations

import os

import pytest

from core import ffmpeg as ff
from tests.gui.cutting_helpers import mean_rgb, two_scenes

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("scene_detect")
    texts = qt.texts("scene_detect")
    assert "Scene Detector" in texts
    assert "Frozen picture" in texts
    assert "SPLIT INTO SCENES" in texts


@pytest.mark.ffmpeg
def test_a_picture_of_each_scene(qt, tmp_path):
    clip = two_scenes(tmp_path / "two scenes.mp4")
    page = qt.open("scene_detect")
    page.src_row.set(clip)
    page.src_row.flush()
    page.act("stills")  # nothing found yet: says so
    assert qt.messages("warning")
    qt.reset()
    out = tmp_path / "out"
    out.mkdir()
    page.dir_var.set(str(out))
    page.detect()
    assert page.detect_job.busy
    qt.wait_idle()
    assert len(page.scenes) == 2 and len(page.bands) == 2
    page.choose(1)
    assert page.timeline.get_playhead() == pytest.approx(2.2, abs=0.05)
    page.act("stills")
    qt.wait_idle()
    assert not qt.messages("error"), qt.messages("error")
    folder = os.path.join(out, "two scenes stills")
    files = sorted(os.listdir(folder))
    assert files == ["two scenes_scene_001.jpg", "two scenes_scene_002.jpg"]
    r, _g, b = mean_rgb(os.path.join(folder, files[0]), None)
    assert r > 200 and b < 60  # the first scene's picture, not the second's
    # split into files, exactly
    page.render()
    qt.wait_idle()
    parts = sorted(os.listdir(os.path.join(out, "two scenes scenes")))
    assert len(parts) == 2
    first = ff.probe(os.path.join(out, "two scenes scenes", parts[0]), use_cache=False)
    assert first.duration == pytest.approx(2.0, abs=0.1)
    # the list, as CSV and EDL
    from gui.pages.cutting.scene_detect import use

    use.save_csv(page, str(tmp_path / "list.csv"))
    use.save_edl(page, str(tmp_path / "list.edl"))
    assert (tmp_path / "list.csv").read_text().count("\n") == 3
    assert "001" in (tmp_path / "list.edl").read_text()


@pytest.mark.ffmpeg
def test_split_needs_scene_changes(qt, tmp_path):
    clip = two_scenes(tmp_path / "clip.mp4")
    page = qt.open("scene_detect")
    page.src_row.set(clip)
    page.src_row.flush()
    page.look_var.set("black")
    assert page.min_var.get() == "0.5"
    page.detect()
    qt.wait_idle()
    page.scenes = [(0.0, 1.0)]  # something found, but not scenes
    page.render()
    assert "Scene changes" in qt.messages("warning")[-1]
    page.look_var.set("cuts")
    assert page.min_var.get() == "1.0"
