"""1.4.6 additions to the cutting room (the cutting-b tools): the pure parts."""

import pytest

from core.ops import crop as crop_ops
from core.ops import reframe as rf


@pytest.mark.parametrize(
    ("across", "down", "x"),
    [(0.0, 0.5, 0), (1.0, 0.5, 1920 - 608), (0.5, 0.5, (1920 - 608) // 2 // 2 * 2)],
)
def test_reframe_fixed_place_reaches_both_edges(across, down, x):
    size, window = (1920, 1080), rf.crop_box(1920, 1080, 9, 16)
    centre = rf.fixed_centre(across, down, size, window)
    script, start = rf.crop_commands([centre], size, window, 30.0, 2.0)
    assert start == (x, 0)
    assert script.count("crop@rf x") == 1  # a still window: one placement, never moved


def test_reframe_fixed_place_is_kept_inside_the_frame():
    assert rf.fixed_centre(-1.0, 2.0, (1000, 1000), (500, 1000)) == (0.25, 0.5)


def test_crop_glides_from_start_to_end():
    assert crop_ops.crop_chain(10, 20, 320, 180) == "crop=320:180:10:20,setsar=1"  # as before
    assert crop_ops.crop_chain(10, 20, 320, 180, to=(10, 20), duration=5) == (
        "crop=320:180:10:20,setsar=1"  # not moving: the plain crop
    )
    chain = crop_ops.crop_chain(0, 20, 320, 180, to=(100, 20), duration=4)
    assert chain.startswith("crop=w=320:h=180:x='0+(100)*clip(t/4.000,0,1)")
    assert ":y='20'" in chain


@pytest.mark.parametrize(
    ("t", "x"), [(0, 0), (1, 15.625), (2, 50), (3, 84.375), (4, 100), (9, 100)]
)
def test_crop_glide_eases_in_and_out(t, x):
    expr = crop_ops.glide(0, 100, 4).replace("clip(", "_clip(")
    value = eval(expr, {"t": t, "_clip": lambda v, lo, hi: min(max(v, lo), hi)})
    assert value == pytest.approx(x)


def test_reverser_backwards_speed():
    from core.ops import reverse as rv

    assert rv.speed_filters(1.0, "30") == ("", "")
    v, a = rv.speed_filters(2.0, "30000/1001")
    assert v == ",setpts=PTS/2.00000,fps=30000/1001" and "atempo" in a
    pieces = rv.plan("boomerang", 10.0, 2.0, 6.0, 1)
    assert rv.output_length(pieces, 2.0) == pytest.approx(4 + 2)  # forwards as it was
    assert rv.output_length(pieces) == pytest.approx(8)


def test_freeze_at_several_moments():
    from core.ops import freeze_frame as fz

    freeze = fz.Freeze(mode="insert", at=3.0, hold=2.0, more=(1.0, 3.0))
    assert freeze.moments() == [1.0, 3.0]  # in order, each once
    assert freeze.windows(6.0) == [(1.0, 3.0), (5.0, 7.0)]  # the second starts after the first
    graph, total, audio = fz.freeze_graph(freeze, 6.0, has_audio=True)
    assert total == 10.0 and audio
    assert "split=3[va][vb][vc]" in graph and graph.count("tpad=start_mode=clone") == 2
    assert "[vb]trim=start=1.0000:end=3.0000" in graph
    assert "asplit=3" in graph and graph.count("adelay=delays=2000") == 2
    # one moment: exactly the graph it always was
    one, total, _a = fz.freeze_graph(
        fz.Freeze(mode="insert", at=1.0, hold=2.0), 6.0, has_audio=True
    )
    assert "split[va][vb]" in one and total == 8.0
    # the other modes ignore the extra moments
    end = fz.Freeze(mode="end", at=1.0, hold=2.0, more=(4.0,))
    assert fz.freeze_graph(end, 6.0, has_audio=True)[1] == 8.0
    assert fz.parse_moments("1.5, x, 3;4") == [1.5, 3.0, 4.0]
    assert fz.join_moments([3, 1.5, 3.0004]) == "1.5, 3"


def test_freeze_flash_only_at_the_freeze():
    from core.ops import freeze_frame as fz

    assert fz.flashes([2.0, 5.0]) == (
        "fade=t=in:st=2.0000:d=0.35:color=white:enable=between(t\\,2.0000\\,2.3500),"
        "fade=t=in:st=5.0000:d=0.35:color=white:enable=between(t\\,5.0000\\,5.3500)"
    )
    zoom = fz.push_in(0.2, [1.0, 4.0], 2.0, (640, 360))
    assert zoom.count("between(t,1.0000,3.0000)") == zoom.count("between(t,4.0000,6.0000)") == 2


def test_looper_fills_a_length():
    from core.ops import looper

    pieces = looper.fill_plan(1.0, 3.0, 6.0, 5.0, keep_context=True)
    assert [(k, a, b) for k, a, b, _s, _l in pieces] == [
        ("plain", 0.0, 1.0),
        ("loop", 1.0, 3.0),
        ("loop", 1.0, 3.0),
        ("loop", 1.0, 2.0),  # the start of one more makes up the rest
        ("plain", 3.0, 6.0),
    ]
    assert looper.output_length(pieces) == pytest.approx(9.0) and looper.loop_count(pieces) == 3
    short = looper.fill_plan(1.0, 3.0, 6.0, 1.0, keep_context=False)
    assert [(a, b) for _k, a, b, _s, _l in short] == [(1.0, 2.0)]  # shorter than one repeat
    exact = looper.fill_plan(0.0, 2.0, 6.0, 6.0, keep_context=True)
    assert looper.loop_count(exact) == 3 and exact[-1][:3] == ("plain", 2.0, 6.0)


@pytest.mark.ffmpeg
def test_join_fades_through_black_between_clips(media):
    from core import concat

    pieces = [concat.Piece.of(media["h264"], 0, 2), concat.Piece.of(media["h264_b"], 0, 0.6)]
    plain, _s = concat.filter_join_command(pieces, "out.mp4")
    assert "fade=t=" not in plain  # as before unless asked
    faded = concat.dip_to_black(pieces, 0.5)
    assert [(p.fade_in, p.fade_out) for p in faded] == [(0.0, 0.5), (0.3, 0.0)]  # half the clip
    graph = concat.filter_join_command(faded, "out.mp4")[0]
    graph = graph[graph.index("-filter_complex") + 1]
    assert "fade=t=out:st=1.500000:d=0.500" in graph and "fade=t=in:d=0.300" in graph
    assert "afade=t=out:st=1.500000:d=0.500" in graph  # the sound dips with the picture


def test_scene_stills_are_the_middle_of_each_scene():
    from core.ops import scenes

    cmds = scenes.stills_cmds("in.mp4", [(0.0, 2.0), (2.0, 7.0)], "/out/x_%03d.jpg")
    assert len(cmds) == 2
    assert cmds[1][cmds[1].index("-ss") + 1] == "4.500" and cmds[1][-1] == "/out/x_002.jpg"
    assert "-frames:v" in cmds[0] and cmds[0][-1] == "/out/x_001.jpg"


@pytest.mark.ffmpeg
def test_timeline_still_command(media, tmp_path):
    from core import ffmpeg as ff
    from core import timeline as tl

    p = tl.Project.new(1280, 720, 25)
    assert tl.still_cmd(p, 0.0, "x.png", str(tmp_path)) is None  # nothing on the timeline
    main = next(t for t in p.tracks if t.kind == "main")
    main.clips.append(tl.clip_for(media["h264"], ff.probe(media["h264"]), 0.0))
    png = tl.still_cmd(p, 99.0, "x.png", str(tmp_path))
    assert png is not None and png[-1] == "x.png" and "png" in png
    assert png[png.index("-frames:v") + 1] == "1"
    assert "scale=" not in png[png.index("-filter_complex") + 1].split("[vout]")[-1]  # full size
    jpg = tl.still_cmd(p, 1.0, "x.JPG", str(tmp_path))
    assert jpg is not None and "mjpeg" in jpg
