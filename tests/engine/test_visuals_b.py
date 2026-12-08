"""Colour Correct, Colour Match, LUT, Scopes, Deshaker, Green Screen, Speed
Ramper and Media Generator: pure helpers plus real renders through the GUI."""

import pytest

from core import filters as fl
from core.ops import color_correct as cc_ops
from core.ops import green_key as gk
from core.ops import lut as lut_ops
from core.ops import scopes as sc
from core.ops import speed_ramp as sr_ops

# ── pure helpers ─────────────────────────────────────────────────────────────


def test_colour_chain_neutral_and_curves():
    assert cc_ops.build_chain(cc_ops.DEFAULTS) == ""
    chain = cc_ops.build_chain({"blacks": -0.1, "whites": 0.1, "shadows": 0.5})
    assert "curves=all='0.100/0 0.25/0.310 0.75/0.750 0.900/1':interp=pchip" in chain
    for look in cc_ops.LOOKS.values():
        values = dict(cc_ops.DEFAULTS, **look)
        cc_ops.build_chain(values)


def test_speed_curve_maths():
    pts = sr_ops.normalise_points([(2, 1.0), (4, 3.0)], 10)
    assert pts[0] == (0.0, 1.0) and pts[-1] == (10, 3.0)
    # 0-2 s at 1x, 2-4 s ramp 1->3x (ln 3 / 1 s), 4-10 s at 3x
    expected = 2 + __import__("math").log(3) + 2
    assert sr_ops.output_duration(pts) == pytest.approx(expected, abs=1e-6)
    assert fl.atempo_chain(0.2) == "atempo=0.5,atempo=0.5,atempo=0.800000"
    assert "rubberband tempo" in sr_ops.tempo_commands(pts, "rubberband")
    assert sr_ops.tempo_commands(pts, "atempo").count("atempo@") >= 4


def test_lut_kinds(tmp_path, media):
    one_d = tmp_path / "c.cube"
    one_d.write_text("LUT_1D_SIZE 2\n0 0 0\n1 1 1\n")
    assert lut_ops.lut_kind(str(one_d)) == "1d"
    assert lut_ops.lut_kind(media["cube"]) == "3d"
    assert lut_ops.lut_kind(str(tmp_path / "h.png")) == "hald"
    assert "blend=all_mode=normal:all_opacity=0.500" in lut_ops.build_chain(
        media["cube"], intensity=0.5
    )


def test_scope_layout_sizes():
    assert sc.scope_box("vectorscope", 1280, 720) == (720, 720)
    assert sc.scope_box("waveform", 1080, 1920, fit="width") == (1080, 608)


def test_green_key_chains():
    assert gk.spill_type("00B140") == "green" and gk.spill_type("0047BB") == "blue"
    assert "despill=type=green" in gk.key_chain("chroma", "00B140", 0.1, 0.1, True)
    assert gk.key_chain("color", "FF0000", 0.1, 0.1, True).startswith("colorkey")
    assert "lumakey=threshold=1" in gk.key_chain("luma_white", "FFFFFF", 0.1, 0.1, True)


# ── renders through the GUI ──────────────────────────────────────────────────


def _video(info):
    return next(s for s in info["streams"] if s["codec_type"] == "video")
