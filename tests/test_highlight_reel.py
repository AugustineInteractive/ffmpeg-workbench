"""Auto Highlights' reel: the chosen highlights joined into one video, in the
order they happen (core/ops/highlight_reel.py and the page)."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core import proc
from core.ops import highlight_reel as hr


def test_the_reel_follows_the_video_and_merges_what_overlaps():
    assert hr.reel_order([(40.0, 50.0), (5.0, 12.0), (10.0, 15.0), (3.0, 3.0)]) == [
        (5.0, 15.0),
        (40.0, 50.0),
    ]
    assert hr.reel_order([]) == []


def test_one_input_per_highlight_each_dipping_to_black():
    cmd, total = hr.reel_cmd("film.mkv", [(60.0, 70.0), (5.0, 9.0)], "reel.mp4", has_audio=True)
    assert total == 14.0
    starts = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-ss"]
    assert starts == ["5.000", "60.000"]  # in the order they happen
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "[0:v:0]setpts=PTS-STARTPTS,format=yuv420p,fade=t=in:st=0:d=0.300" in graph
    assert "[1:a:0]" in graph and graph.endswith("concat=n=2:v=1:a=1[v][a]")
    silent, _t = hr.reel_cmd("film.mkv", [(1.0, 2.0)], "reel.mp4", has_audio=False)
    assert "-an" in silent and ":a]" not in silent[silent.index("-filter_complex") + 1]
    with pytest.raises(ValueError):
        hr.reel_cmd("film.mkv", [], "reel.mp4", has_audio=True)


@pytest.mark.ffmpeg
def test_a_real_reel(tmp_path, media):
    out = str(tmp_path / "reel.mp4")
    cmd, total = hr.reel_cmd(media["h264"], [(4.0, 5.5), (0.5, 2.0)], out, has_audio=True)
    assert proc.run(cmd, timeout=120).ok
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(total, abs=0.1) and total == 3.0
    assert info.has_audio and (info.width, info.height) == (1280, 720)
