"""A collage of up to 100 clips (core/grid.py), and FFmpeg commands too long for a
command line (core/cmdline.py): layouts, the graph, the sound, and real renders."""

from __future__ import annotations

import os
import random
import subprocess
from concurrent.futures import ThreadPoolExecutor

import pytest

from core import cmdline, grid
from core import encoders as enc
from core import ffmpeg as ff

# ── Layouts up to 100 clips ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    "n,size,kind",
    [
        (36, (1920, 1080), "grid 6×6"),
        (64, (1920, 1080), "grid 8×8"),
        (100, (1920, 1080), "grid 10×10"),
        (100, (1080, 1080), "grid 10×10"),
    ],
)
def test_many_clips_of_the_canvas_shape_make_a_square_grid(n, size, kind):
    aspect = size[0] / size[1]
    for mode in ("fit", "fill"):
        assert grid.best_layout([aspect] * n, *size, gap=4, mode=mode).kind == kind


@pytest.mark.parametrize("seed", range(6))
def test_up_to_100_clips_of_any_shape_fit_without_overlapping(seed):
    rnd = random.Random(seed)
    n = rnd.randint(26, grid.MAX_CLIPS)
    W, H = rnd.choice([(1920, 1080), (1080, 1920), (1080, 1080), (3840, 2160)])
    shapes = [rnd.choice([16 / 9, 9 / 16, 4 / 3, 1.0, 2.39]) for _ in range(n)]
    for mode in ("fit", "fill"):
        lay = grid.best_layout(shapes, W, H, gap=rnd.choice([0, 4]), mode=mode)
        assert len(lay.rects) == n
        for x, y, w, h in lay.rects:
            assert w % 2 == 0 and h % 2 == 0 and w >= 2 and h >= 2
            assert x >= 0 and y >= 0 and x + w <= W + 2 and y + h <= H + 2
        boxes = sorted(lay.rects)
        for i, (x1, y1, w1, h1) in enumerate(boxes):
            for x2, y2, w2, h2 in boxes[i + 1 :]:
                assert min(x1 + w1, x2 + w2) - max(x1, x2) <= 2 or (
                    min(y1 + h1, y2 + h2) - max(y1, y2) <= 2
                )


def test_a_fixed_10x10_grid_has_ten_rows_of_ten():
    lay = grid.uniform([16 / 9] * 100, 1920, 1080, 10, 4)
    assert (lay.cols, lay.rows) == (10, 10)
    assert len({r[1] for r in lay.rects}) == 10 and len({r[0] for r in lay.rects}) == 10


def test_a_layout_handed_out_is_the_callers_own():
    a = grid.best_layout([16 / 9] * 9, 1920, 1080)
    a.rects.clear()
    assert len(grid.best_layout([16 / 9] * 9, 1920, 1080).rects) == 9


# ── Re-arranging, sound and inputs with many clips ────────────────────────────

CANVAS = grid.Canvas(1920, 1080, fps="25", gap=4)


def _ending_one_by_one(n: int) -> list[grid.Clip]:
    return [grid.Clip(i, 16 / 9, 1.0 + i * 0.05, True) for i in range(n)]


def test_re_arranging_100_clips_happens_a_few_times_not_100():
    clips = _ending_one_by_one(100)
    total = 7.0
    timing = grid.Timing(total, loop=False, end="reflow")
    placed = grid.where_shown(clips, CANVAS, timing)
    starts = sorted({p.start for p in placed})
    assert len(starts) <= grid.MAX_STRETCHES
    for c in clips:  # each clip is shown from the start until it ends, never after
        mine = [p for p in placed if p.index == c.index]
        assert mine[0].start == 0.0
        assert max(p.end for p in mine) == pytest.approx(c.duration, abs=1e-6)
    graph, _a = grid.collage_filter(clips, CANVAS, timing)
    assert graph.count("concat=n=") == 1
    assert graph.count("overlay=") <= 100 * grid.MAX_STRETCHES


def test_with_few_clips_every_end_still_re_arranges():
    clips = _ending_one_by_one(5)
    placed = grid.where_shown(clips, CANVAS, grid.Timing(2.0, loop=False, end="reflow"))
    assert sorted({p.start for p in placed}) == pytest.approx([0.0, 1.0, 1.05, 1.1, 1.15])


@pytest.mark.parametrize("tracks,gain", [(1, 1.0), (2, 1.0), (4, 1.0), (16, 0.5), (100, 0.2)])
def test_mixing_many_clips_turns_them_down(tracks, gain):
    assert grid.mix_gain(tracks) == pytest.approx(gain)


def test_the_mix_of_100_clips_is_turned_down_before_the_limiter():
    graph, has_a = grid.collage_filter(
        _ending_one_by_one(100), CANVAS, grid.Timing(3.0, audio="mix")
    )
    assert has_a and "amix=inputs=100:" in graph and "volume=0.2000,alimiter" in graph
    two, _a = grid.collage_filter(_ending_one_by_one(2), CANVAS, grid.Timing(3.0, audio="mix"))
    assert "volume=" not in two  # a few clips: as before


def test_each_clip_is_scaled_to_its_space_straight_away():
    graph, _a = grid.collage_filter(_ending_one_by_one(100), CANVAS, grid.Timing(3.0))
    for i in range(100):
        assert f"[{i}:v]setpts=PTS-STARTPTS,scale=" in graph


@pytest.mark.parametrize(
    "clips,threads", [(1, None), (4, None), (5, 6), (8, 4), (16, 2), (32, 1), (100, 1)]
)
def test_many_inputs_decode_on_fewer_threads_each(clips, threads):
    assert grid.decoder_threads(clips) == threads
    opts = grid.input_options(clips, loop=True)
    assert opts[-2:] == ["-stream_loop", "-1"]
    assert (["-threads", str(threads)] == opts[:2]) == (threads is not None)


def test_the_collage_command_reads_every_clip():
    venc = enc.video("h264", "low", hw="off", container="mp4")
    paths = [f"/clips/{i}.mp4" for i in range(100)]
    cmd = grid.collage_cmd(
        paths, "[0:v]null[v]", venc, "mp4", 3.0, "/o.mp4", audio=False, loop=True
    )
    assert cmd.count("-i") == 100 and cmd.count("-stream_loop") == 100
    assert cmd.count("-threads") >= 100


# ── Commands too long for a command line ──────────────────────────────────────


def _cmd(graph: str, inputs: int = 2) -> list[str]:
    ins = [a for i in range(inputs) for a in ("-i", f"C:\\Clips\\clip {i}.mp4")]
    return ["ffmpeg", "-y", *ins, "-filter_complex", graph, "-map", "[v]", "out.mp4"]


def test_the_length_is_counted_as_windows_would():
    assert cmdline.command_length(["ab"]) == 3  # and a space
    assert cmdline.command_length(["a b"]) == 6  # quoted
    assert cmdline.command_length(['a"b']) == 5  # a\"b
    assert cmdline.command_length([""]) == 3  # ""
    for arg in ("a\\b c\\", 'say "hi"', "C:\\x\\", '\\\\"q', "tab\there", "[0:v]null[v]"):
        assert cmdline.command_length([arg]) == len(subprocess.list2cmdline([arg])) + 1
    assert cmdline.command_length(["\U0001f600"]) == 3  # two UTF-16 units


def test_a_short_command_is_left_as_it_is(tmp_path):
    cmd = _cmd("[0:v]null[v]")
    made: list[str] = []
    ready, folder = cmdline.fit(cmd, lambda: made.append("x") or str(tmp_path))
    assert ready == cmd and folder is None and not made


def test_a_long_graph_goes_in_a_file(tmp_path):
    graph = ";".join(f"[{i}:v]scale=64:36,setsar=1[p{i}]" for i in range(2000))
    cmd = _cmd(graph)
    assert cmdline.too_long(cmd)
    ready, folder = cmdline.fit(cmd, lambda: str(tmp_path))
    assert folder == str(tmp_path)
    at = ready.index("-/filter_complex")
    assert "-filter_complex" not in ready and graph not in ready
    with open(ready[at + 1], encoding="utf-8") as fh:
        assert fh.read() == graph
    assert ready[:at] == cmd[:at] and ready[at + 2 :] == cmd[at + 2 :]
    assert not cmdline.too_long(ready)


def test_a_budget_decides(tmp_path):
    cmd = _cmd("[0:v]null[v]")
    ready, folder = cmdline.fit(cmd, lambda: str(tmp_path), budget=50)
    assert folder and "-/filter_complex" in ready


def test_one_huge_argument_goes_in_a_file_on_any_system(tmp_path):
    graph = "null," * 40_000 + "null"  # 200 KB: past Linux's limit for one argument
    ready, folder = cmdline.fit(_cmd(graph), lambda: str(tmp_path), budget=10**9)
    assert folder and "-/filter_complex" in ready


def test_simple_filter_chains_go_in_files_too(tmp_path):
    cmd = ["ffmpeg", "-i", "a.mp4", "-vf", "null," * 9000 + "null", "-af", "anull", "o.mp4"]
    ready = cmdline.graphs_to_files(cmd, str(tmp_path))
    assert ready[3] == "-/vf" and ready[5] == "-/af"
    assert sorted(os.listdir(tmp_path)) == ["graph1.txt", "graph2.txt"]


def test_with_too_many_long_folder_names_windows_refuses():
    long_dir = "C:\\" + "\\".join(["a very long folder name indeed"] * 11)
    many = ["ffmpeg"] + [a for i in range(100) for a in ("-i", f"{long_dir}\\clip {i}.mp4")]
    cmd = [*many, "-filter_complex", "x" * 50_000, "out.mp4"]
    assert not cmdline.fits_at_all(cmd, windows=True)
    assert cmdline.fits_at_all(cmd, windows=False)
    assert cmdline.fits_at_all(_cmd("x" * 50_000, inputs=100), windows=True)


def test_the_graph_files_are_removed_afterwards():
    with cmdline.fitted(_cmd("null," * 9000 + "null")) as ready:
        path = ready[ready.index("-/filter_complex") + 1]
        assert os.path.isfile(path)
    assert not os.path.exists(os.path.dirname(path))


@pytest.mark.ffmpeg
def test_ffmpeg_runs_a_graph_too_long_for_the_command_line(tmp_path):
    graph = "[0:v]" + "null," * 8000 + "scale=32:18[v]"
    out = str(tmp_path / "long.mp4")
    cmd = [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=s=64x36:d=0.3:r=10"]
    cmd += ["-filter_complex", graph, "-map", "[v]", "-c:v", "libx264", out]
    assert cmdline.too_long(cmd)
    res = ff.run(cmd)
    assert res.returncode == 0, res.log_tail[-5:]
    assert ff.probe(out, use_cache=False).require_video().width == 32


# ── A real collage of 100 clips ───────────────────────────────────────────────

_COLOURS = ["red", "blue", "green", "yellow", "white"]


def _make_clips(folder, n: int, seconds) -> list[str]:
    """*n* tiny clips with a colour and a tone each (clip i: colour i % 5)."""

    def one(i: int) -> str:
        path = os.path.join(folder, f"clip with a longish name number {i:03d}.mp4")
        d = seconds(i)
        subprocess.run(
            [
                ff.ffmpeg_path(), "-y", "-loglevel", "error",
                "-f", "lavfi", "-i", f"color=c={_COLOURS[i % 5]}:s=64x36:r=10:d={d}",
                "-f", "lavfi", "-i", f"sine=f={200 + i * 7}:d={d}:sample_rate=22050",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "32k", "-shortest", path,
            ],
            check=True,
            timeout=60,
        )  # fmt: skip
        return path

    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(one, range(n)))


def _pixel(path: str, at: float, x: int, y: int) -> tuple[int, int, int]:
    vf = f"crop=2:2:{x}:{y},scale=1:1,format=rgb24"
    cmd = [ff.ffmpeg_path(), "-v", "error", "-ss", str(at), "-i", path, "-frames:v", "1"]
    r = ff.capture([*cmd, "-vf", vf, "-f", "rawvideo", "-"], text=False)
    assert r.returncode == 0
    return r.stdout[0], r.stdout[1], r.stdout[2]


@pytest.fixture(scope="module")
def hundred(tmp_path_factory):
    folder = tmp_path_factory.mktemp("hundred clips")
    return _make_clips(str(folder), 100, lambda i: round(0.5 + (i % 10) * 0.05, 2))


@pytest.mark.ffmpeg
def test_a_real_collage_of_100_clips(hundred, tmp_path):
    clips = [grid.Clip(i, 16 / 9, ff.duration_of(p), True) for i, p in enumerate(hundred)]
    canvas = grid.Canvas(640, 360, fps="10", gap=0)
    timing = grid.Timing(1.0, audio="mix")
    graph, has_a = grid.collage_filter(clips, canvas, timing)
    out = str(tmp_path / "hundred.mp4")
    venc = enc.video("h264", "low", hw="off", container="mp4")
    cmd = grid.collage_cmd(hundred, graph, venc, "mp4", 1.0, out, audio=has_a, loop=True)
    assert cmdline.too_long(cmd)  # (so the graph went in a file)
    res = ff.run(cmd, duration=1.0, timeout=240)
    assert res.returncode == 0, res.log_tail[-8:]
    info = ff.probe(out, use_cache=False)
    assert (info.width, info.height) == (640, 360) and info.has_audio
    assert info.duration == pytest.approx(1.0, abs=0.15)
    lay = grid.best_layout([c.aspect for c in clips], 640, 360)
    assert lay.kind == "grid 10×10"
    for i in (0, 1, 57, 99):  # the middle of clip i's space shows its colour
        x, y, w, h = lay.rects[i]
        r, g, b = _pixel(out, 0.8, x + w // 2 - 1, y + h // 2 - 1)
        want = _COLOURS[i % 5]
        if want == "red":
            assert r > 150 and g < 90 and b < 90
        elif want == "blue":
            assert b > 150 and r < 90 and g < 90
        elif want == "green":
            assert g > 80 and r < 90 and b < 90


@pytest.mark.ffmpeg
def test_100_clips_re_arranging_as_they_end(hundred, tmp_path):
    clips = [grid.Clip(i, 16 / 9, ff.duration_of(p), True) for i, p in enumerate(hundred)]
    canvas = grid.Canvas(320, 180, fps="10", gap=0)
    total = max(c.duration for c in clips)
    timing = grid.Timing(total, loop=False, end="reflow", audio="first")
    graph, has_a = grid.collage_filter(clips, canvas, timing)
    out = str(tmp_path / "reflow.mp4")
    venc = enc.video("h264", "low", hw="off", container="mp4")
    cmd = grid.collage_cmd(hundred, graph, venc, "mp4", total, out, audio=has_a, loop=False)
    res = ff.run(cmd, duration=total, timeout=240)
    assert res.returncode == 0, res.log_tail[-8:]
    assert ff.probe(out, use_cache=False).duration == pytest.approx(total, abs=0.15)
    # at the end only the longest clips are left, bigger than a hundredth of the frame
    last = [p for p in grid.where_shown(clips, canvas, timing) if p.start > 0]
    assert last and all(p.rect[2] > 32 for p in last if p.start == max(q.start for q in last))
