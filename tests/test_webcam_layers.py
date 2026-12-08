"""Webcam Studio's layers in the engine: a source follows its layer when the
layers change order (the camera is never opened twice), nothing outlives the
studio, and what a layer remembers, where it was drawn and what a take
recorded for it all go by the layer, not by its place."""

from __future__ import annotations

from typing import ClassVar

import pytest

pytest.importorskip("numpy")  # (not installed for Python 3.11 on CI)

pytest.importorskip("numpy")

from core.webcam import compose, record, sources, studio


def _vision() -> bool:
    from core import packs

    return packs.available()


CAM = sources.Spec(kind="camera", camera=None, width=640, height=480)
VIDEO = sources.Spec(kind="video", paths=("clip.mp4",))
PICTURE = sources.Spec(kind="picture", paths=("still.png",))


class FakeSource:
    """Stands in for sources.Source: notes when it is started and stopped."""

    log: ClassVar[list[tuple[str, str]]] = []

    def __init__(self, spec: sources.Spec) -> None:
        self.spec = spec
        self.stopped = False
        self.after: tuple[FakeSource, ...] = ()
        self.ended = False
        self.error = ""

    def start(self, after=()) -> FakeSource:
        self.after = tuple(after)
        FakeSource.log.append(("start", self.spec.kind))
        return self

    def stop(self) -> None:
        self.stopped = True
        FakeSource.log.append(("stop", self.spec.kind))

    def wait(self, timeout: float = 3.0) -> bool:
        return True

    @property
    def alive(self) -> bool:
        return not self.stopped

    def latest(self):
        return None, 0


@pytest.fixture
def live(monkeypatch):
    """A studio whose sources are fakes and whose picture loop isn't run."""
    FakeSource.log = []
    monkeypatch.setattr(sources, "Source", FakeSource)
    monkeypatch.setattr(studio.tasks, "start_service", lambda *_a, **_k: None)
    s = studio.Studio()
    yield s
    s.stop()


def _cam_ready(spec: sources.Spec) -> sources.Spec:
    from core.webcam import devices

    cam = devices.Camera("/dev/video0", "Cam", ((640, 480),), True, 5000.0)
    return sources.Spec(**{**spec.__dict__, "camera": cam})


def _scene(*layers: compose.Layer) -> compose.Scene:
    return compose.Scene(layers=tuple(layers))


def test_sources_are_matched_by_their_settings_not_their_place():
    keep, unused = studio.match_sources([CAM, VIDEO], [VIDEO, CAM])
    assert keep == [1, 0] and unused == set()
    keep, unused = studio.match_sources([CAM, VIDEO], [PICTURE, CAM])
    assert keep == [None, 0] and unused == {1}
    keep, unused = studio.match_sources([VIDEO, VIDEO], [VIDEO, None])
    assert keep == [0, None] and unused == {1}  # the one in the same place is kept
    keep, unused = studio.match_sources([None, CAM], [CAM, CAM])
    assert keep == [1, None] and unused == set()  # one source can't serve two layers


def test_changing_the_layers_order_restarts_nothing(live):
    cam = _cam_ready(CAM)
    live.set_scene(_scene(compose.Layer(source=cam), compose.Layer(source=VIDEO)))
    live.start()
    camera, video = live.source(0), live.source(1)
    FakeSource.log.clear()
    live.set_scene(_scene(compose.Layer(source=VIDEO), compose.Layer(source=cam)))
    assert FakeSource.log == []  # the camera isn't reopened at its new place
    assert live.source(0) is video and live.source(1) is camera


def test_a_source_is_found_by_its_layers_key(live):
    cam = _cam_ready(CAM)
    live.set_scene(_scene(compose.Layer(source=VIDEO, key=2), compose.Layer(source=cam, key=1)))
    live.start()
    assert live.source_of(1) is live.source(1) and live.source_of(2) is live.source(0)
    assert live.source_of(3) is None


def test_hiding_a_layer_stops_only_its_source_and_showing_it_starts_one(live):
    cam = _cam_ready(CAM)
    live.set_scene(_scene(compose.Layer(source=cam, key=1), compose.Layer(source=VIDEO, key=2)))
    live.start()
    camera = live.source(0)
    FakeSource.log.clear()
    hidden = compose.Layer(source=VIDEO, key=2, visible=False)
    live.set_scene(_scene(compose.Layer(source=cam, key=1), hidden))
    assert FakeSource.log == [("stop", "video")]
    assert live.source(0) is camera and live.source(1) is None
    live.set_scene(_scene(compose.Layer(source=cam, key=1), compose.Layer(source=VIDEO, key=2)))
    assert FakeSource.log[-1] == ("start", "video")


def test_a_new_camera_waits_for_the_old_one_to_let_go(live):
    cam = _cam_ready(CAM)
    live.set_scene(_scene(compose.Layer(source=cam, key=1)))
    live.start()
    old = live.source(0)
    bigger = sources.Spec(**{**cam.__dict__, "width": 1280, "height": 720})
    live.set_scene(_scene(compose.Layer(source=bigger, key=1)))
    new = live.source(0)
    assert new is not old and old.stopped
    assert old in new.after  # it opens the device only once the old one has closed


def test_stop_stops_every_source_and_waits_for_them(live):
    cam = _cam_ready(CAM)
    live.set_scene(_scene(compose.Layer(source=cam, key=1), compose.Layer(source=VIDEO, key=2)))
    live.start()
    made = [live.source(0), live.source(1)]
    live.set_scene(_scene(compose.Layer(source=cam, key=1)))  # the video: stopped, winding down
    live.stop()
    assert all(s.stopped for s in made)
    assert live.source(0) is None


@pytest.mark.skipif(not _vision(), reason="the Vision pack is not installed")
def test_a_layers_memory_and_box_follow_it_when_the_order_changes():
    pytest.importorskip("cv2")
    import numpy as np

    comp = compose.Compositor(live=False)
    red = np.zeros((90, 160, 3), np.uint8)
    red[:] = (0, 0, 255)
    blue = np.zeros((90, 160, 3), np.uint8)
    blue[:] = (255, 0, 0)
    big = compose.Layer(key=1)
    small = compose.Layer(key=2, x=0.75, y=0.75, size=0.5, height=0.5)
    comp.compose(compose.Scene(320, 180, 30, (big, small)), [red, blue], 0.0)
    memory = {k: comp._layers[k] for k in (1, 2)}
    assert comp.placed[1] == pytest.approx((0.0, 0.0, 1.0, 1.0))
    assert comp.placed[2] == pytest.approx((0.5, 0.5, 1.0, 1.0))
    out = comp.compose(compose.Scene(320, 180, 30, (small, big)), [blue, red], 0.04)
    assert comp._layers[1] is memory[1] and comp._layers[2] is memory[2]
    assert comp.placed[2] == pytest.approx((0.5, 0.5, 1.0, 1.0))
    assert tuple(out[170, 310]) == (0, 0, 255)  # the big red one is in front now


def test_a_take_finds_each_layers_feed_after_the_layers_change_order():
    cam = [record.Segment("take/camera0.mkv", 0.0, 0.0, 2.0)]
    take = record.Take("take", 2.0, "", [cam, []], {1: "still.png"}, keys=(7, 9))
    swapped = (compose.Layer(key=9), compose.Layer(key=7))
    assert [take.feed_of(i, layer) for i, layer in enumerate(swapped)] == [1, 0]
    assert take.feed_of(2, compose.Layer(key=11)) == -1  # a layer added since: nothing recorded
    old = record.Take("take", 2.0, "", [cam, []])  # a take without keys: by place
    assert [old.feed_of(i, layer) for i, layer in enumerate(swapped)] == [0, 1]


@pytest.mark.ffmpeg
def test_no_reader_or_program_outlives_stop(monkeypatch, tmp_path):
    """Stopped while a video is still being looked at (before its FFmpeg starts):
    stop() returns only once the reader has ended, so nothing starts after it."""
    import subprocess
    import threading
    import time

    from core import ffmpeg as ff
    from core import packs

    if not packs.available():
        pytest.skip("the Vision pack is not installed")
    clip = str(tmp_path / "clip.mp4")
    subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25",
         "-t", "2", "-pix_fmt", "yuv420p", clip],
        check=True, timeout=60,
    )  # fmt: skip
    real_probe = ff.try_probe

    def slow_probe(path, *a, **k):
        time.sleep(0.6)
        return real_probe(path, *a, **k)

    monkeypatch.setattr(ff, "try_probe", slow_probe)
    live = studio.Studio((320, 180))
    live.set_scene(_scene(compose.Layer(source=sources.Spec(kind="video", paths=(clip,)))))
    live.start()
    time.sleep(0.2)  # the reader is looking at the clip
    live.stop()
    readers = [t for t in threading.enumerate() if t.name.startswith("Webcam-")]
    assert not [t for t in readers if t.is_alive()]
    assert ff.active_count() == 0
