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
