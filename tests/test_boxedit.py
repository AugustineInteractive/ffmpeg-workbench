"""Dragging boxes on the picture (Manual Crop, Privacy Blur): handles on the
corners and the middle of each edge, an edge grabbed anywhere along it, and
an edge drag that only ever moves that edge - a sideways wobble while
cropping the top must not change the width."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core import boxedit

BOX = (100.0, 50.0, 200.0, 100.0)  # x 100-300, y 50-150


@pytest.mark.parametrize(
    ("x", "y", "part"),
    [
        (100, 50, "tl"),
        (300, 50, "tr"),
        (100, 150, "bl"),
        (300, 150, "br"),
        (200, 50, "t"),  # middle handle
        (130, 52, "t"),  # anywhere along the edge
        (270, 148, "b"),
        (101, 100, "l"),
        (299, 120, "r"),
        (200, 100, "move"),
        (50, 100, None),
        (200, 200, None),
    ],
)
def test_hit(x, y, part):
    assert boxedit.hit(BOX, x, y, 8) == part


def test_eight_handles_corners_and_edge_middles():
    pts = boxedit.handle_points(100, 50, 300, 150)
    assert len(pts) == 8
    assert (200, 50) in pts and (200, 150) in pts and (100, 100) in pts and (300, 100) in pts


def test_top_edge_drag_ignores_sideways_movement():
    x, y, w, h = boxedit.drag("t", BOX, dx=37, dy=20, bounds=(640, 360))
    assert (x, w) == (100, 200)
    assert (y, h) == (70, 80)


def test_locked_ratio_side_edge_drag_keeps_shape_about_the_middle():
    x, y, w, h = boxedit.drag("r", BOX, 100, 0, (640, 360), ratio=(2, 1))
    assert (x, w, h) == (100, 300, 150)
    assert y + h / 2 == 100  # same centre


def test_side_edge_drag_ignores_vertical_movement():
    x, y, w, h = boxedit.drag("r", BOX, dx=40, dy=-25, bounds=(640, 360))
    assert (y, h) == (50, 100)
    assert (x, w) == (100, 240)


def test_corner_drag_moves_both_sides():
    assert boxedit.drag("br", BOX, 10, 20, (640, 360)) == (100, 50, 210, 120)


def test_edges_stay_inside_and_keep_a_minimum_size():
    assert boxedit.drag("t", BOX, 0, -500, (640, 360))[1] == 0
    x, _y, w, _h = boxedit.drag("l", BOX, 1000, 0, (640, 360), minimum=16)
    assert w == 16 and x == 284


def test_move_stays_inside():
    assert boxedit.drag("move", BOX, 1000, 1000, (640, 360)) == (440, 260, 200, 100)


def test_locked_ratio_edge_drag_keeps_shape_about_the_middle():
    x, _y, w, h = boxedit.drag("b", BOX, 0, 50, (640, 360), ratio=(2, 1))
    assert h == 150 and w == 300
    assert x + w / 2 == 200  # same centre
    assert w / h == 2


def test_locked_ratio_corner_drag_keeps_shape():
    x, y, w, h = boxedit.drag("br", BOX, 40, 0, (640, 360), ratio=(2, 1))
    assert (x, y) == (100, 50)
    assert w / h == 2


def _ev(x: float, y: float) -> SimpleNamespace:
    return SimpleNamespace(x=int(x), y=int(y))
