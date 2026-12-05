"""Auto Highlights' reel: the chosen highlights joined into one video, in the
order they happen (core/ops/highlight_reel.py and the page)."""

from __future__ import annotations

from types import SimpleNamespace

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


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_the_page_makes_a_reel_of_the_chosen_highlights(ui, media, outdir, monkeypatch):
    tab = ui.open("Auto Highlights")
    tab.load_file(media["h264"])
    found = [
        SimpleNamespace(start=3.0, end=4.5, length=1.5, score=1.0, reasons=("loud",)),
        SimpleNamespace(start=0.5, end=1.5, length=1.0, score=0.8, reasons=()),
        SimpleNamespace(start=5.0, end=5.8, length=0.8, score=0.5, reasons=()),
    ]
    tab._show(0, found)
    tab.tree.selection_set(("0", "1"))
    out = str(outdir / "reel.mp4")
    monkeypatch.setattr(tab, "suggest_output", lambda *_a, **_k: out)
    tab.make_reel()
    ui.wait_idle(120)
    assert not ui.dialogs.errors() and not ui.dialogs.warnings()
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(2.5, abs=0.1)  # the two chosen, not the third

    tab.tree.selection_set(())
    tab.found = []
    tab.make_reel()  # nothing found yet: said, nothing made
    assert any(d[0] == "showinfo" for d in ui.dialogs.log)
