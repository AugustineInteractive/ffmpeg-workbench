"""Rotate & Flip, Manual Crop, Side-by-Side, Smart Reframe and Beat Sync."""

import pytest

from core import beats as beats_core
from core import ffmpeg as ff
from core.ops import beat_montage as bm
from core.ops import crop as crop_ops
from core.ops import reframe as rf
from core.ops import side_by_side as side_by_side_ops


def test_pure_helpers():
    assert crop_ops.fit_aspect(1920, 1080, 9, 16) == (656, 0, 606, 1080)
    assert rf.crop_box(1920, 1080, 9, 16) == (608, 1080)
    plan = bm.frame_plan([0.5, 1.0, 1.5], 2.0, 30)
    assert sum(f for _s, f in plan) == 60 and [s for s, _f in plan] == [0.0, 0.5, 1.0, 1.5]
    segs = bm.assign_sources(plan, [("a", 1.0), ("b", 10.0)], "sequential", 30)
    assert [s[0] for s in segs] == ["a", "b", "a", "b"]
    assert all(
        start + frames / 30 <= dur + 1e-6
        for (path, start, frames), (p2, dur) in zip(
            segs, [("a", 1.0), ("b", 10.0)] * 2, strict=False
        )
    )
    assert side_by_side_ops.cells("grid", 4, 1920, 1080)[3] == (960, 540, 960, 540)


@pytest.mark.ffmpeg
def test_beat_detection_on_click_track(tmp_path):
    song = str(tmp_path / "drums.m4a")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "aevalsrc='0.8*sin(2*PI*55*t)*exp(-25*mod(t,0.5))':s=44100:d=20",
            "-c:a",
            "aac",
            song,
        ]
    )
    on = beats_core.onset_strength(beats_core.envelope(song))
    bpm = 60 * beats_core.ENV_RATE / beats_core.estimate_tempo(on)
    assert bpm == pytest.approx(120, abs=1)
    beats = beats_core.beat_grid(on, beats_core.estimate_tempo(on))
    assert beats_core.find_beats(song)[1] == pytest.approx(120, abs=1)
    assert all(min(abs(b - round(b * 2) / 2), 0.5) < 0.03 for b in beats)
