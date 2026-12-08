"""Chapter Markers, Thumbnail Maker and Video Collage."""

import subprocess

import pytest

from core import ffmpeg as ff
from core import grid
from core.ops import chapters


def test_chapter_parsing_and_rules():
    found = chapters.parse_chapter_text("0:00 Intro\n1:02:03.5 - Deep dive\n(12:30) Outro")
    assert found == [(0.0, "Intro"), (3723.5, "Deep dive"), (750.0, "Outro")]
    C = chapters.Chapter
    assert chapters.youtube_issues([C(0, "a"), C(15, "b"), C(30, "c")], 60) == []
    assert any(
        "10 seconds" in i for i in chapters.youtube_issues([C(0, "a"), C(5, "b"), C(30, "c")], 60)
    )
    assert any(
        "0:00" in i for i in chapters.youtube_issues([C(3, "a"), C(15, "b"), C(30, "c")], 60)
    )


def test_picture_in_picture_geometry_even():
    g, has_a = grid.pip_filter(
        [True] * 3, grid.Canvas(1921, 1081, gap=5), shortest=True, audio="first"
    )
    assert "pad=1920:1080" in g and "scale=480:270" in g and has_a
    g, _ = grid.pip_filter(
        [True, False, True], grid.Canvas(1920, 1080, gap=4), shortest=False, audio="mix"
    )
    assert "amix=inputs=2" in g and "overlay" in g


def test_auto_layout_choices():
    from core import grid

    assert (
        grid.best_layout([16 / 9] * 5, 1920, 1080, gap=8).kind == "rows 2-3"
    )  # two big, three below
    assert grid.best_layout([16 / 9] * 4, 1920, 1080).kind == "grid 2×2"
    assert (
        grid.best_layout([9 / 16] * 3, 1920, 1080).kind == "grid 3×1"
    )  # portrait clips side by side
    lay = grid.best_layout([16 / 9, 9 / 16, 4 / 3], 1920, 1080, gap=4)
    for x, y, w, h in lay.rects:
        assert (
            x >= 0
            and y >= 0
            and x + w <= 1920 + 2
            and y + h <= 1080 + 2
            and w % 2 == 0
            and h % 2 == 0
        )


def _colour_clip(path, colour, seconds):
    subprocess.run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c={colour}:s=640x360:r=25:d={seconds}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            path,
        ],
        check=True,
    )


def _rgb_at(path, at, x, y):
    r = subprocess.run(
        [
            ff.ffmpeg_path(),
            "-v",
            "error",
            "-ss",
            str(at),
            "-i",
            path,
            "-frames:v",
            "1",
            "-vf",
            f"crop=4:4:{x}:{y},scale=1:1,format=rgb24",
            "-f",
            "rawvideo",
            "-",
        ],
        capture_output=True,
        check=True,
    )
    return tuple(r.stdout[:3])


@pytest.mark.parametrize("seed", range(40))
def test_auto_layout_any_canvas_any_clips(seed):
    """Random canvas sizes and clip shapes: rectangles stay inside, never overlap, even sizes."""
    import random

    from core import grid

    rnd = random.Random(seed)
    W, H = rnd.randrange(200, 8192, 2), rnd.randrange(200, 8192, 2)
    shapes = [
        rnd.choice([16 / 9, 9 / 16, 4 / 3, 3 / 4, 1.0, 21 / 9, 2.39, 1.9, rnd.uniform(0.3, 3.5)])
        for _ in range(rnd.randint(1, 25))
    ]
    gap = rnd.choice([0, 2, 8, 20])
    for mode in ("fit", "fill"):
        lay = grid.best_layout(shapes, W, H, gap=gap, mode=mode)
        assert len(lay.rects) == len(shapes)
        for x, y, w, h in lay.rects:
            assert w % 2 == 0 and h % 2 == 0 and w >= 2 and h >= 2
            assert x >= 0 and y >= 0 and x + w <= W + 2 and y + h <= H + 2
        boxes = sorted(lay.rects)
        for i, (x1, y1, w1, h1) in enumerate(boxes):
            for x2, y2, w2, h2 in boxes[i + 1 :]:
                overlap_w = min(x1 + w1, x2 + w2) - max(x1, x2)
                overlap_h = min(y1 + h1, y2 + h2) - max(y1, y2)
                assert overlap_w <= 2 or overlap_h <= 2  # at most rounding slivers
        if mode == "fit":  # whole clips: shapes kept (within rounding)
            for (_x, _y, w, h), a in zip(lay.rects, shapes, strict=False):
                assert abs(w / h - a) / a < 0.08 or min(w, h) < 40
