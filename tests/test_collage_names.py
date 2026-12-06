"""core/grid.py: where each clip of a collage is shown, and when - and its name
drawn there."""

from __future__ import annotations

import pytest

from core import encoders as enc
from core import ffmpeg as ff
from core import grid, proc

CANVAS = grid.Canvas(1280, 720, fps="25", gap=4)
CLIPS = [grid.Clip(0, 16 / 9, 6.0), grid.Clip(1, 16 / 9, 3.0), grid.Clip(2, 16 / 9, 6.0)]


def test_without_rearranging_each_clip_keeps_its_place_all_the_way():
    placed = grid.where_shown(CLIPS, CANVAS, grid.Timing(6.0))
    lay = grid.best_layout([c.aspect for c in CLIPS], 1280, 720, gap=4)
    assert [(p.index, p.rect, p.start, p.end) for p in placed] == [
        (i, lay.rects[i], 0.0, 6.0) for i in range(3)
    ]


def test_a_clip_that_leaves_its_cell_takes_its_name_with_it():
    placed = grid.where_shown(CLIPS, CANVAS, grid.Timing(6.0, loop=False, end="background"))
    assert [p.end for p in placed] == [6.0, 3.0, 6.0]


def test_rearranging_gives_a_place_per_stretch():
    placed = grid.where_shown(CLIPS, CANVAS, grid.Timing(6.0, loop=False, end="reflow"))
    first = [p for p in placed if p.start == 0.0]
    then = [p for p in placed if p.start == 3.0]
    assert [p.index for p in first] == [0, 1, 2] and all(p.end == 3.0 for p in first)
    assert [p.index for p in then] == [0, 2] and all(p.end == 6.0 for p in then)
    assert then[0].rect != first[0].rect  # two clips now share the frame


def test_names_go_in_the_bottom_left_of_each_picture():
    placed = grid.where_shown(CLIPS, CANVAS, grid.Timing(6.0))
    text = grid.names_script(placed, {0: "Camera {A}", 1: " ", 2: "Wide"}, CANVAS).render()
    lines = [x for x in text.splitlines() if x.startswith("Dialogue:")]
    assert len(lines) == 2  # a blank name is left out
    x, y, w, h = placed[0].rect
    pad = max(4, max(12, min(64, round(min(w, h * 1.6) * 0.045))) // 2)
    assert "\\an1" in lines[0] and f"\\pos({x + pad},{y + h - pad})" in lines[0]
    assert "Camera \\{A\\}" in lines[0] and "Wide" in lines[1]


def test_the_names_are_drawn_on_the_finished_picture():
    graph, _a = grid.collage_filter(CLIPS, CANVAS, grid.Timing(6.0), names_ass="/tmp/n.ass")
    video = [p for p in graph.split(";") if p.endswith("[v]")]
    # (the path as the filter writes it: escaped on Windows, D\\:/tmp/n.ass)
    assert len(video) == 1 and "ass=filename=" in video[0] and "/tmp/n.ass" in video[0]
    plain, _a = grid.collage_filter(CLIPS, CANVAS, grid.Timing(6.0))
    assert "ass=" not in plain


def _crop_rgb(path: str, at: float, box: tuple[int, int, int, int]) -> bytes:
    x, y, w, h = box
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-ss", str(at), "-i", path]
    vf = f"crop={w}:{h}:{x}:{y},format=rgb24"
    r = ff.capture([*cmd, "-vf", vf, "-frames:v", "1", "-f", "rawvideo", "-"], text=False)
    assert r.returncode == 0
    return r.stdout


@pytest.mark.ffmpeg
def test_a_real_collage_with_names(tmp_path, media):
    paths = [media["h264"], media["h264_b"]]
    clips = [grid.Clip(i, 16 / 9, ff.duration_of(p)) for i, p in enumerate(paths)]
    canvas = grid.Canvas(640, 360, fps="25", gap=4)
    timing = grid.Timing(2.0, audio="none")
    placed = grid.where_shown(clips, canvas, timing)
    names = grid.names_script(placed, {0: "Left", 1: "Right"}, canvas)
    venc = enc.video("h264", "low", hw="off", container="mp4")
    outs = {}
    for named in (False, True):
        ass_path = names.write(str(tmp_path / "names.ass")) if named else ""
        graph, has_a = grid.collage_filter(clips, canvas, timing, names_ass=ass_path)
        out = str(tmp_path / f"collage_{named}.mp4")
        cmd = grid.collage_cmd(paths, graph, venc, "mp4", 2.0, out, audio=has_a, loop=True)
        assert proc.run(cmd, timeout=120).ok
        outs[named] = out
    x, y, _w, h = placed[0].rect
    corner = (x, y + h - 30, 60, 30)  # where the first name is
    top = (x, y, 60, 30)  # nothing there

    def apart(a: bytes, b: bytes) -> float:  # how far apart on average (lossy video: a level or so)
        return sum(abs(i - j) for i, j in zip(a, b, strict=True)) / len(a)

    assert apart(_crop_rgb(outs[True], 1.0, corner), _crop_rgb(outs[False], 1.0, corner)) > 8
    assert apart(_crop_rgb(outs[True], 1.0, top), _crop_rgb(outs[False], 1.0, top)) < 1.5
