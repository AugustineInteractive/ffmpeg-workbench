"""1.4.6 additions to the cutting room (the cutting-b tools): the pure parts."""

import pytest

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
