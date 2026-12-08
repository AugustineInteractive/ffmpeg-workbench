"""Webcam Studio's two layers on the page: swapping them moves everything
about each one at once, and the camera keeps running through it."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core import packs
from core.webcam import devices

pytestmark = pytest.mark.skipif(not packs.available(), reason="the Vision pack is not installed")

SIZES = ((640, 480), (1280, 720))


@pytest.fixture(scope="module")
def clip(tmp_path_factory) -> str:
    out = str(tmp_path_factory.mktemp("webcam_layers") / "clip.mp4")
    subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25",
         "-t", "3", "-pix_fmt", "yuv420p", out],
        check=True, timeout=60,
    )  # fmt: skip
    return out


@pytest.fixture
def camera(monkeypatch, clip):
    """A camera whose pictures are the clip, looped; each opening is noted."""
    opened: list[tuple[int, int]] = []

    def fake_input(cam, width, height, fps):
        opened.append((width, height))
        return ["-readrate", "1", "-stream_loop", "-1", "-i", clip]

    monkeypatch.setattr(devices, "camera_input", fake_input)
    cam = devices.Camera("/dev/video9", "Test camera (video9)", SIZES, True, 5000.0)
    from tabs.social.webcam import tab as page

    monkeypatch.setattr(page, "_find_devices", lambda: ([cam], []))
    return cam, opened


def _kinds(scene) -> list[str]:
    return [layer.source.kind if layer.visible else "-" for layer in scene.layers]


@pytest.mark.gui
def test_swapping_moves_each_layers_whole_source_and_keeps_the_camera(ui, clip, camera):
    from tabs.kit.webcam_panels import KINDS

    cam, opened = camera
    tab = ui.fresh("Webcam Studio")
    tab._start()
    ui.wait_for(lambda: tab.source_rows[0].cameras == [cam], 20)
    under, over = tab.source_rows
    under.size.set("640x480")
    under.fps.set("15")
    over.kind.set(KINDS["video"])
    over.loop.set(False)
    over.set_paths([clip])
    studio = tab.studio
    try:
        ui.wait_for(lambda: studio.source(0) is not None and studio.source(0).latest()[1] > 2, 30)
        running, opens = studio.source(0), len(opened)
        scenes = []
        real = studio.set_scene
        studio.set_scene = lambda scene: (scenes.append(scene), real(scene))[1]
        try:
            tab.swap_layers()
        finally:
            studio.set_scene = real
        _check_swapped(tab, scenes, clip, cam)
        assert studio.source(1) is running and len(opened) == opens  # the camera wasn't reopened
    finally:
        studio.stop()
    assert not _readers()  # (the app may be busy with other programs of its own)


def _readers() -> list[str]:
    import threading

    return [t.name for t in threading.enumerate() if t.name.startswith("Webcam") and t.is_alive()]


def _check_swapped(tab, scenes, clip, cam) -> None:
    under, over = tab.source_rows
    assert [_kinds(s) for s in scenes] == [["video", "camera"]]  # never both the same
    v_under, v_over = under.values(), over.values()
    assert (v_under["kind"], v_under["paths"], v_under["loop"]) == ("video", (clip,), False)
    assert (v_over["kind"], v_over["camera"], v_over["width"], v_over["fps"]) == (
        "camera",
        cam,
        640,
        15,
    )
