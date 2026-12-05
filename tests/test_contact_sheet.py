"""core/ops/contact_sheet.py: picking moments, the header, sizes, and a real sheet."""

from __future__ import annotations

import os

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core import ffmpeg as ff
from core import proc
from core.ops import contact_sheet as cs

durations = st.floats(min_value=1.0, max_value=20_000.0, allow_nan=False)
counts = st.integers(min_value=1, max_value=240)
variants = st.integers(min_value=-50, max_value=50)
skips = st.floats(min_value=0.0, max_value=60.0, allow_nan=False)


@given(durations, counts, variants, skips, skips)
def test_even_picks_are_in_order_and_inside_the_video(duration, count, variant, head, tail):
    times = cs.sample_times(
        duration, count, cs.Picking(skip_start=head, skip_end=tail, variant=variant)
    )
    assert len(times) == count
    assert times == sorted(times)
    assert all(0.0 <= t <= duration for t in times)


@given(durations, counts, variants)
def test_each_set_is_new(duration, count, variant):
    """Next set and previous set never show the same moments as this one."""
    here = cs.sample_times(duration, count, cs.Picking(variant=variant))
    for other in (variant - 1, variant + 1):
        there = cs.sample_times(duration, count, cs.Picking(variant=other))
        if duration / count > 0.05:  # distinguishable at millisecond rounding
            assert here != there


def test_the_first_set_is_the_middle_of_each_slot():
    assert cs.sample_times(100.0, 4, cs.Picking()) == [12.5, 37.5, 62.5, 87.5]


def test_skipping_the_start_and_end_leaves_out_titles_and_credits():
    times = cs.sample_times(100.0, 4, cs.Picking(skip_start=10, skip_end=10))
    assert times == [20.0, 40.0, 60.0, 80.0]


@given(durations, st.integers(min_value=1, max_value=60), variants, st.lists(st.floats(0, 20_000)))
def test_scene_picks_stay_in_their_slot(duration, count, variant, cuts):
    picking = cs.Picking(sampling=cs.Sampling.SCENES, variant=variant)
    times = cs.sample_times(duration, count, picking, sorted(cuts))
    step = duration / count
    for i, t in enumerate(times):
        # (the very end can't be grabbed: picks stop 50 ms before it)
        assert min(i * step, duration - 0.05) - 1e-3 <= t <= min((i + 1) * step, duration) + 1e-3


def test_scene_picks_land_just_after_a_cut_and_every_set_differs():
    picking = cs.Picking(sampling=cs.Sampling.SCENES)
    assert cs.sample_times(100.0, 2, picking, [10.0, 70.0]) == [10.5, 70.5]
    nxt = cs.sample_times(
        100.0, 2, cs.Picking(sampling=cs.Sampling.SCENES, variant=1), [10.0, 70.0]
    )
    assert nxt[0] != 10.5 and nxt[1] != 70.5


def test_cuts_are_read_from_the_log():
    log = [
        "[Parsed_metadata_2 @ 0x1] frame:0    pts:250     pts_time:10.01",
        "[Parsed_metadata_2 @ 0x1] lavfi.scene_score=0.51",
        "[Parsed_metadata_2 @ 0x1] frame:1    pts:700     pts_time:28",
        "[Parsed_metadata_2 @ 0x1] frame:1    pts:700     pts_time:28",
    ]
    assert cs.parse_cuts(log) == [10.01, 28.0]


@pytest.mark.parametrize(
    ("n", "text"),
    [(0, "0 bytes"), (1023, "1023 bytes"), (1536, "1.50 KB"), (5 * 1024**3, "5.00 GB")],
)
def test_sizes_read_naturally(n, text):
    assert cs.size_text(n) == text


def _info(**more) -> ff.MediaInfo:
    video = ff.Stream(
        0, "video", codec="hevc", profile="Main 10", width=3840, height=2160, fps=23.976
    )
    audio = ff.Stream(1, "audio", codec="eac3", sample_rate=48000, channel_layout="5.1(side)")
    base = {"path": "/films/Night Walk.mkv", "format_name": "matroska,webm", "duration": 5400.0}
    return ff.MediaInfo(**{**base, "size": 4 * 1024**3, "streams": (video, audio), **more})


def test_the_header_shows_what_was_ticked():
    lines = cs.header_lines(_info(), cs.Labels())
    assert lines[0] == "Night Walk.mkv"
    assert "4.00 GB" in lines[1] and "01:30:00" in lines[1] and "3840×2160" in lines[1]
    assert "23.976 fps" in lines[1]
    assert lines[2] == "Video: HEVC (Main 10)   ·   Audio: E-AC-3, 48 kHz, 5.1(side)"
    only = cs.header_lines(
        _info(), cs.Labels(details=frozenset({cs.Detail.RESOLUTION}), title="Rushes")
    )
    assert only == ["Rushes", "3840×2160"]
    assert cs.header_lines(_info(), cs.Labels(details=frozenset())) == []


def test_tiles_keep_the_picture_shape_and_the_sheet_adds_up():
    layout = cs.Layout(cols=3, rows=2, tile_width=301, gap=7, margin=10, border=2)
    geo = cs.geometry(_info(), layout, header=50)
    assert (geo.tile_w, geo.tile_h) == (300, 168)
    assert geo.width % 2 == 0 and geo.width >= 2 * 10 + 3 * 304 + 2 * 7
    assert geo.height >= 10 + 50 + 2 * 172 + 7 + 10
    assert geo.cell(layout, 4) == (10 + 304 + 7 + 2, 60 + 172 + 7 + 2)


def _run(cmd: list[str], _done: float) -> bool:
    return proc.run(cmd, timeout=60).ok


@pytest.mark.parametrize(
    ("name", "ext"),
    [("h264", "png"), ("vertical_noaudio", "jpg"), ("hevc10", "webp"), ("nasty", "png")],
)
def test_a_real_sheet(tmp_path, media, name, ext):
    info = ff.probe(media[name])
    layout = cs.Layout(cols=3, rows=2, tile_width=160, border=2)
    labels = cs.Labels(numbers=True, timestamps=cs.Corner.TOP_LEFT)
    p = cs.plan(info, layout, labels, cs.Picking(variant=3))
    out = str(tmp_path / f"sheet.{ext}")
    cs.make(p, str(tmp_path), out, _run)
    sheet = ff.probe(out, use_cache=False).require_video()
    assert (sheet.width, sheet.height) == (p.geo.width, p.geo.height)
    assert os.path.getsize(out) > 1000


def test_a_moment_that_cant_be_read_gets_a_plain_tile(tmp_path, media):
    info = ff.probe(media["h264"])
    p = cs.plan(info, cs.Layout(cols=2, rows=1, tile_width=96), cs.Labels(), cs.Picking())
    late = cs.Plan(p.src, (1.0, info.duration + 30), p.geo, p.layout, p.labels, p.lines)
    done: list[float] = []

    def run(cmd: list[str], fraction: float) -> bool:
        done.append(fraction)
        return _run(cmd, fraction)

    cs.make(late, str(tmp_path), str(tmp_path / "sheet.png"), run)
    assert os.path.getsize(tmp_path / "sheet.png") > 500
    assert done == sorted(done) and done[-1] == 1.0


def test_a_cancelled_sheet_stops(tmp_path, media):
    p = cs.plan(ff.probe(media["h264"]), cs.Layout(cols=2, rows=2), cs.Labels(), cs.Picking())
    with pytest.raises(ff.CancelledError):
        cs.make(p, str(tmp_path), str(tmp_path / "sheet.png"), _run, cancelled=lambda: True)


# ── Skipping dark frames ─────────────────────────────────────────────────────


def test_dark_frames_are_read_from_the_log():
    log = ["junk", "[Parsed_blackframe_1 @ 0x1] frame:0 pblack:97 pts:0 t:0.000000 type:I"]
    assert cs.parse_dark(log) == 97.0
    assert cs.parse_dark(["nothing here"]) is None


@given(st.floats(0, 100), st.floats(0.01, 5), st.floats(0, 100))
def test_a_dark_moment_moves_at_most_half_a_slot_and_stays_inside(t, step, last):
    t = min(t, last)
    for moved in cs.nudges(t, step, last):
        assert 0.0 <= moved <= last + 1e-9
        assert abs(moved - t) <= 2 * step + 1e-3
        assert moved != t


def test_the_nearest_lit_moment_wins_and_a_dark_film_stays_as_it_is():
    def look_dark_until(lit_from: float):
        def look(cmd: list[str]) -> list[str]:
            at = float(cmd[cmd.index("-ss") + 1])
            return [f"frame:0 pblack:{0 if at >= lit_from else 100} pts:0"]

        return look

    assert cs.lit_time("v.mp4", 10.0, 1.0, 60.0, look_dark_until(0.0)) == 10.0
    assert cs.lit_time("v.mp4", 10.0, 1.0, 60.0, look_dark_until(11.0)) == 11.0
    assert cs.lit_time("v.mp4", 10.0, 1.0, 60.0, look_dark_until(12.0)) == 12.0
    assert cs.lit_time("v.mp4", 10.0, 1.0, 60.0, look_dark_until(99.0)) == 10.0  # all dark
    assert cs.lit_time("v.mp4", 10.0, 1.0, 60.0, lambda _cmd: []) == 10.0  # unreadable


@pytest.fixture
def fade_to_black(tmp_path):
    """6.5 s: a test picture, 1.5 s of black from 2.5 s, the picture again."""
    path = str(tmp_path / "black_gap.mp4")
    graph = (
        "testsrc2=s=320x180:d=2.5[a];color=black:s=320x180:d=1.5[b];"
        "testsrc2=s=320x180:d=2.5[c];[a][b][c]concat=n=3"
    )
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-y", "-f", "lavfi", "-i", graph]
    assert proc.run([*cmd, "-pix_fmt", "yuv420p", path], timeout=60).ok
    return path


def _look(cmd: list[str]) -> list[str]:
    return proc.run(cmd, timeout=60, merge_stderr=True).stdout.splitlines()


def test_a_sheet_skips_the_black_gap_between_scenes(tmp_path, fade_to_black):
    info = ff.probe(fade_to_black)
    layout = cs.Layout(cols=1, rows=1, tile_width=96)
    plain = cs.plan(info, layout, cs.Labels(), cs.Picking())
    assert 2.5 < plain.times[0] < 4.0  # the middle of the video is black
    out = str(tmp_path / "sheet.png")
    assert cs.make(plain, str(tmp_path), out, _run, look=_look) == plain.times  # not asked

    p = cs.plan(info, layout, cs.Labels(), cs.Picking(skip_dark=True))
    (moved,) = cs.make(p, str(tmp_path), out, _run, look=_look)
    assert not 2.5 <= moved <= 4.0
    dark = cs.parse_dark(_look(cs.dark_cmd(fade_to_black, moved)))
    assert dark is not None and dark < cs.DARK
    assert os.path.getsize(out) > 500
