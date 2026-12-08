"""Video Reverser, Freeze Frame, Clip Looper, Scene Detector and Sequencer."""

from core.ops import freeze_frame as freeze_ops
from core.ops import looper, scenes
from core.ops import reverse as rv


def test_pure_helpers():
    assert rv.reverse_chunks(0, 25, 10) == [(15, 25), (5, 15), (0, 5)]
    assert rv.plan("range", 10, 2, 5, 1) == [("fwd", 0.0, 2), ("rev", 2, 5), ("fwd", 5, 10)]
    assert len(rv.plan("pingpong", 10, 0, 2, 3)) == 6
    assert rv.chunk_seconds(3840, 2160, 60) < rv.chunk_seconds(1280, 720, 30)
    assert looper.loop_units("accel", 3, 2.0) == [(1.0, 1.0), (2.0, 1.0), (4.0, 1.0)]
    assert scenes.scene_ranges([0.0, 2.0, 5.0], 8.0) == [(0.0, 2.0), (2.0, 5.0), (5.0, 8.0)]
    freeze = freeze_ops.Freeze(mode="insert", at=1.0, hold=2.0)
    graph, total, audio = freeze_ops.freeze_graph(freeze, 6.0, has_audio=True)
    assert total == 8.0 and audio and "tpad=start_mode=clone:start_duration=2.0000" in graph
