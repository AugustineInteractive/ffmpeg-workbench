"""core/keyframes.py: overlays moving by keyframes (Image Watermark, PiP, text Watermarker)."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core import keyframes as kf

KEYS = [kf.Key(0, 20, 30, 60, 0, 1), kf.Key(1, 80, 30, 120, 45, 0.5), kf.Key(2, 50, 70, 100, 0, 1)]


def test_values_between_keys():
    assert kf.value_at(KEYS, "x", -1) == 20  # held before the first
    assert kf.value_at(KEYS, "x", 0.5) == pytest.approx(50)  # half way (smooth is symmetric)
    assert kf.value_at(KEYS, "x", 0.25, "linear") == pytest.approx(35)
    assert kf.value_at(KEYS, "x", 0.25, "smooth") < 35  # eases in
    assert kf.value_at(KEYS, "y", 9) == 70  # held after the last
    assert kf.ordered([kf.Key(2), kf.Key(1), kf.Key(2, x=9)])[-1].x == 9  # one per moment


def test_expression_matches_python():
    """FFmpeg evaluates expr() (here as a grey level) to the same value as value_at()."""
    import re

    e = re.sub(r"\bt\b", "T", kf.expr(KEYS, "x"))
    src = ["-f", "lavfi", "-i", "color=s=16x16:d=4:r=25"]
    for at in (0.0, 0.32, 1.0, 1.72, 3.0):
        r = subprocess.run(
            [
                ff.ffmpeg_path(),
                "-v",
                "error",
                *src,
                "-ss",
                f"{at}",
                "-vf",
                f"format=gray,geq=lum='{e}'",
                "-frames:v",
                "1",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "gray",
                "-",
            ],
            capture_output=True,
            timeout=30,
        )
        assert r.returncode == 0, r.stderr
        assert r.stdout[0] == pytest.approx(kf.value_at(KEYS, "x", at), abs=1.5), at


@pytest.mark.ffmpeg
def test_a_layer_moves_turns_and_fades_without_ghosts(media, tmp_path):
    lay = kf.layer(KEYS, (320, 180))
    assert "rotate=" in lay.filters and "pad=" in lay.filters and "geq" in lay.filters
    out = str(tmp_path / "kf.mp4")
    graph = (
        f"[1:v]scale=320:180,{lay.filters}[lg];"
        f"[0:v][lg]overlay=x='{lay.x}':y='{lay.y}':format=auto[v]"
    )
    r = subprocess.run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-v",
            "error",
            "-i",
            media["h264"],
            "-i",
            media["h264_b"],
            "-t",
            "2",
            "-filter_complex",
            graph,
            "-map",
            "[v]",
            "-c:v",
            "libx264",
            out,
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert r.returncode == 0, r.stderr[-600:]
    assert ff.probe(out, use_cache=False).duration == pytest.approx(2, abs=0.1)


def test_text_moves_by_keyframes():
    from core.ops.text_watermark import TextMark, build_script

    sc = build_script(TextMark(text="HELLO", keys=tuple(KEYS)), 1280, 720, 5.0)
    text = sc.render()
    assert text.count("\\move(") == 2  # one per stretch between keys
    assert "\\frz-45.00" in text and "\\alpha&H80&" in text
    assert max(e[2] for e in sc.events) == 5.0  # held to the end
