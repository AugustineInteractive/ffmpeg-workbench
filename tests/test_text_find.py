"""The Text Blurrer's finder: text laid over a video is found with its box and
the times it's there; the picture's own edges, borders and still scenery are
not offered as sure finds."""

from __future__ import annotations

import os
import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import text_find as tf

W, H = 1280, 720  # the video the grids pretend to come from
GW, GH = tf.grid_size(W, H)
DUR = 15.0
RATE = tf.rate_for(DUR)
N = round(DUR * RATE)


def _grids(
    marks: list[tuple[int, int, int, int, range]], motion: float = 10.0, value: int = 200
) -> list[tf.Grid]:
    """N samples; each mark (x, y, w, h cells, samples) is strong where it is."""
    out = []
    for i in range(N):
        cells = bytearray(GW * GH)
        for x, y, w, h, when in marks:
            if i in when:
                for r in range(y, y + h):
                    for c in range(x, x + w):
                        cells[r * GW + c] = value
        out.append(tf.Grid(i / RATE, bytes(cells), motion))
    return out


def test_text_for_the_whole_video_is_found_and_sure():
    found = tf.find(_grids([(10, 70, 30, 5, range(N))]), W, H, DUR)
    assert len(found) == 1
    f = found[0]
    assert (f.start, f.end, f.textlike, f.sure) == (0.0, None, True, True)
    assert f.x == pytest.approx(10 / GW) and f.w == pytest.approx(30 / GW)
    assert f.y == pytest.approx(70 / GH) and f.h == pytest.approx(5 / GH)


def test_text_for_a_while_has_its_times():
    a, b = round(4 * RATE), round(10 * RATE)
    found = tf.find(_grids([(100, 10, 40, 5, range(a, b))]), W, H, DUR)
    assert len(found) == 1
    f = found[0]
    # the grids average the stretch before each sample: times come out about right
    assert 2.0 <= f.start <= 4.5
    assert f.end is not None and 8.0 <= f.end <= 11.0


def test_short_flashes_are_not_offered():
    found = tf.find(_grids([(100, 10, 40, 5, range(8, 10))]), W, H, DUR)
    assert found == []


def test_lines_and_specks_are_not_text():
    marks = [
        (0, 40, GW, 1, range(N)),  # a border line across the frame
        (5, 5, 2, 2, range(N)),  # a speck
    ]
    assert tf.find(_grids(marks), W, H, DUR) == []


def test_two_stacked_edges_are_only_a_maybe():
    marks = [(20, 30, 40, 1, range(N)), (20, 33, 40, 1, range(N))]  # rows 30 and 33, gap between
    found = tf.find(_grids(marks), W, H, DUR)
    assert found and not any(f.sure for f in found)


def test_still_camera_keeps_only_lines_of_text():
    marks = [
        (20, 20, 12, 12, range(N)),  # a square shape in the scenery
        (60, 70, 40, 4, range(N)),  # a line of text
    ]
    found = tf.find(_grids(marks, motion=1.0), W, H, DUR)
    assert len(found) == 1 and found[0].x == pytest.approx(60 / GW)


def test_a_logo_for_most_of_the_video_is_offered_but_not_as_text():
    found = tf.find(_grids([(140, 4, 10, 10, range(N))]), W, H, DUR)
    assert len(found) == 1 and not found[0].textlike and found[0].sure


def _lettered(
    strong: range, faint: range, faint_value: int, gaps_too: bool = False
) -> list[tf.Grid]:
    """A watermark (x 100-129, y 5-8): letter columns and the gaps between them.
    Clear while *strong*, then only *faint_value* while *faint* (on the gaps too
    when *gaps_too*: a faint smear with no letter shape)."""
    out = []
    for i in range(N):
        cells = bytearray(GW * GH)
        for r in range(5, 9):
            for c in range(100, 130):
                gap = c % 3 == 2
                if i in strong:
                    cells[r * GW + c] = 0 if gap else 200
                elif i in faint and (gaps_too or not gap):
                    cells[r * GW + c] = faint_value
        out.append(tf.Grid(i / RATE, bytes(cells), 10.0))
    return out


def test_a_watermark_that_goes_faint_is_followed_to_the_end():
    """White text over a white sky: its edges drop below STRONG, but the letter
    shape still shows, so the blur carries on (it used to stop there)."""
    cut = round(0.6 * N)
    found = tf.find(_lettered(range(cut), range(cut, N), 30), W, H, DUR)
    assert len(found) == 1 and found[0].end is None


def test_a_faint_smear_without_the_letter_shape_is_not_followed():
    cut = round(0.6 * N)
    found = tf.find(_lettered(range(cut), range(cut, N), 30, gaps_too=True), W, H, DUR)
    assert len(found) == 1
    assert found[0].end is not None and found[0].end < 0.8 * DUR


def test_the_same_thing_found_twice_a_moment_apart_is_one_item():
    """Gone for a couple of seconds, back in the same place: one item, the gap covered."""
    a, b = round(0.45 * N), round(0.6 * N)
    found = tf.find(_grids([(10, 70, 30, 5, range(a)), (10, 70, 30, 5, range(b, N))]), W, H, DUR)
    assert len(found) == 1
    assert (found[0].start, found[0].end) == (0.0, None)


def test_padding_stays_inside_the_frame():
    f = tf.Found(0.0, 0.95, 0.3, 0.05, 0.0, None).padded()
    assert f.x == 0.0 and f.y + f.h <= 1.0 and f.w > 0.3


def test_nothing_found_in_nothing():
    assert tf.find([], W, H, DUR) == []


def test_finds_overlays_on_a_moving_picture(tmp_path):
    """A zooming fractal (always moving) with a 'handle' for the whole video and a
    'caption' from 4 s to 8 s - letters drawn as bars, so no font is needed."""
    src = str(tmp_path / "overlay.mp4")
    letters = ",".join(
        f"drawbox=x={40 + i * 22}:y=300:w=12:h=34:color=white:t=fill" for i in range(12)
    )
    caption = ",".join(
        f"drawbox=x={360 + i * 20}:y=30:w=10:h=30:color=yellow:t=fill:enable='between(t,4,8)'"
        for i in range(10)
    )
    cmd = [
        ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "mandelbrot=s=640x360:r=25:start_scale=1.5:end_scale=0.05",
        "-t", "12", "-vf", f"{letters},{caption},format=yuv420p",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", src,
    ]  # fmt: skip
    if subprocess.run(cmd, check=False).returncode or not os.path.exists(src):
        pytest.skip("this FFmpeg can't make the test video")
    # text-shaped finds only: the fractal's zoom centre never changes either, and is offered as a logo
    found = [
        f for f in tf.find(tf.sample(src, 640, 360, 12.0), 640, 360, 12.0) if f.sure and f.textlike
    ]
    handle = [f for f in found if f.y * 360 > 250]
    caption_ = [f for f in found if f.y * 360 < 80]
    assert len(handle) == 1 and handle[0].start == 0.0 and handle[0].end is None
    assert handle[0].x * 640 < 50 and (handle[0].x + handle[0].w) * 640 > 280
    assert len(caption_) == 1 and caption_[0].end is not None
    assert 2.5 <= caption_[0].start <= 4.5 and 7.5 <= caption_[0].end <= 9.5


# ── the picture's own steady edges are not sure finds ────────────────────────

BOX = (40, 40, 30, 5)  # x, y, w, h cells: a line of text, or a patch of leaves
K = tf.window_frames(DUR)


def _patterned(box_value, around_value) -> list[tf.Grid]:
    """N samples: *box_value(i, r, c)* inside BOX, *around_value(i, r, c)* in the
    cells around it (kept below STRONG so they never join the box)."""
    x, y, w, h = BOX
    out = []
    for i in range(N):
        cells = bytearray(GW * GH)
        for r in range(y - 3, y + h + 3):
            for c in range(x - 4, x + w + 4):
                inside = y <= r < y + h and x <= c < x + w
                cells[r * GW + c] = box_value(i, r, c) if inside else around_value(i, r, c)
        out.append(tf.Grid(i / RATE, bytes(cells), 10.0))
    return out


def _drifting(i: int, r: int, c: int, high: int, low: int) -> int:
    """A pattern that moves on by a cell every stretch (swaying leaves, grass)."""
    return high if (c + r + i // K) % 3 == 0 else low


def _letters(_i: int, _r: int, c: int, high: int = 200) -> int:
    return 0 if c % 3 == 2 else high


def test_swaying_leaves_are_only_a_maybe():
    """Steady within each stretch, but a different pattern from one stretch to
    the next - and so is what's around them: offered, not sure."""
    grids = _patterned(
        lambda i, r, c: _drifting(i, r, c, 200, 60), lambda i, r, c: _drifting(i, r, c, 35, 5)
    )
    found = tf.find(grids, W, H, DUR)
    assert found and not any(f.sure for f in found)


def test_text_over_a_busy_changing_picture_stays_sure():
    """Letters that keep their place while the picture around them changes: sure,
    even though the picture shows through the box too."""

    def box(i: int, r: int, c: int) -> int:
        return _letters(i, r, c) if c < 55 else _drifting(i, r, c, 200, 60)

    grids = _patterned(box, lambda i, r, c: _drifting(i, r, c, 35, 5))
    found = tf.find(grids, W, H, DUR)
    assert len(found) == 1 and found[0].sure


def _partly_kept(i: int, r: int, c: int) -> int:
    """A faint shape that mostly holds: fixed marks with a little drifting detail."""
    return _letters(i, r, c, 60) if c % 5 else _drifting(i, r, c, 60, 0)


def test_busy_still_scenery_is_only_a_maybe():
    """A still camera: the shape mostly holds, but what's around it is as busy as
    the box and doesn't change either - the scene's own (rocks, bark)."""
    found = tf.find(_patterned(_partly_kept, lambda i, r, c: 38 if c % 2 else 20), W, H, DUR)
    assert found and not any(f.sure for f in found)


def test_the_same_shape_with_quiet_surroundings_stays_sure():
    found = tf.find(_patterned(_partly_kept, lambda i, r, c: 0), W, H, DUR)
    assert len(found) == 1 and found[0].sure


def test_the_same_shape_with_changing_surroundings_stays_sure():
    grids = _patterned(_partly_kept, lambda i, r, c: _drifting(i, r, c, 38, 20))
    found = tf.find(grids, W, H, DUR)
    assert len(found) == 1 and found[0].sure
