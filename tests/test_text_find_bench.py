"""A small, fast run of devtools/text_find_bench.py: real text drawn by FFmpeg
over textured, moving pictures is found as sure finds, and a picture's own
steady detail (a zooming fractal's centre) is not offered as a sure one.

The full measurement (every text set on every background, and Big Buck Bunny
when given) is ``python devtools/text_find_bench.py --bbb FILE``."""

from __future__ import annotations

import pytest

from devtools import text_find_bench as bench

pytestmark = pytest.mark.ffmpeg


@pytest.fixture(scope="module")
def scores(tmp_path_factory) -> dict[str, bench.Score]:
    out = str(tmp_path_factory.mktemp("text_find_bench"))
    clips = bench.smoke_clips()
    try:
        bench.render_all(clips, out, jobs=4)
    except RuntimeError as exc:  # no drawtext (libfreetype) in this FFmpeg
        pytest.skip(f"this FFmpeg can't draw the test texts: {exc}")
    return {clip.name: bench.measure(clip, out) for clip in clips}


def test_every_text_is_found_as_sure(scores):
    missed = [m for s in scores.values() for m in s.missed]
    assert not missed
    assert sum(s.texts for s in scores.values()) == 8


def test_a_moving_pictures_own_steady_centre_is_not_a_sure_find(scores):
    """The fractal zooms into the same point the whole time: its centre's edges
    stay put, but they don't keep their shape - offered as a maybe at most."""
    s = scores["smoke/mandelbrot"]
    assert s.false_sure == 0


def test_text_over_a_busy_moving_picture_brings_no_sure_false_finds(scores):
    for name in ("smoke/gravel+caption", "smoke/cellauto+subs"):
        assert scores[name].false_sure == 0, scores[name].false_boxes
