"""The Text Blurrer's "Remove": the letter mask (insides of letters filled,
the picture between them left alone; no clear letters = the whole box) and
the quick fill's mask image."""

from __future__ import annotations

from core.ops import text_remove as trm


def _mask(rows: list[str]) -> tuple[bytes, int, int]:
    return bytes(255 if ch == "#" else 0 for row in rows for ch in row), len(rows[0]), len(rows)


def test_the_inside_of_a_letter_is_filled_but_not_the_gaps_between_letters():
    rows = [
        "....................",
        ".#####..............",
        ".#...#.......####...",
        ".#####.......#..#...",
        ".............####...",
        "....................",
    ]
    m, w, h = _mask(rows)
    out = trm.fill_holes(m, w, h)
    assert out[2 * w + 3] == 255  # inside the first letter
    assert out[3 * w + 15] == 255  # inside the second
    assert out[0] == 0 and out[5 * w + 10] == 0  # the picture around them


def test_a_big_enclosed_area_is_picture_not_a_letter():
    rows = ["#" * 20] + ["#" + "." * 18 + "#"] * 8 + ["#" * 20]
    m, w, h = _mask(rows)
    out = trm.fill_holes(m, w, h)
    assert out[5 * w + 10] == 0  # 144 of 200 pixels: far more than a letter's inside


def test_no_letters_or_a_busy_picture_fills_the_whole_box():
    assert trm.letters_or_box(bytes(100)) == b"\xff" * 100
    assert trm.letters_or_box(b"\xff" * 90 + bytes(10)) == b"\xff" * 100
    some = b"\xff" * 20 + bytes(80)
    assert trm.letters_or_box(some) == some


def test_the_mask_image_is_the_frame_with_the_letters_in_place(tmp_path):
    inner = b"\xff\x00\x00\xff"  # 2 x 2
    path = trm.write_mask(inner, (3, 1, 2, 2), (8, 4), str(tmp_path))
    data = open(path, "rb").read()
    head, pixels = data[:11], data[11:]
    assert head == b"P5\n8 4\n255\n" and len(pixels) == 32
    assert pixels[1 * 8 + 3] == 255 and pixels[1 * 8 + 4] == 0
    assert pixels[2 * 8 + 4] == 255 and sum(pixels) == 2 * 255
    assert trm.write_mask(inner, (3, 1, 2, 2), (8, 4), str(tmp_path)) == path  # made once


def test_boxes_stay_inside_the_frame():
    assert trm.clamp_box((-5, 90, 50, 50), (100, 100)) == (0, 90, 50, 10)
