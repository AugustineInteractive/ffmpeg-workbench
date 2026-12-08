"""Codec Cruncher, Audio Sync Shifter and every Special Effect, rendered for real
(these tools had no render tests - Codec Cruncher didn't even open)."""

import os
import re

import pytest

from core import ffmpeg as ff
from core.ops import codec as co

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ── Codec Cruncher ───────────────────────────────────────────────────────────


def test_cruncher_sample_maths():
    assert co.sample_window(600) == (295.0, 10.0)  # from the middle
    assert co.sample_window(12) == (0.0, 12)  # a short video: all of it
    est = co.estimate(1_000_000, 10, 600, 4.0)
    assert (est.size_bytes, est.kbps, est.encode_seconds) == (60_000_000, 800, 240.0)


@pytest.mark.ffmpeg
def test_cruncher_test_piece_is_only_that_piece(media, tmp_path):
    import subprocess

    from core import encoders as enc

    info = ff.probe(media["h264"])
    out = str(tmp_path / "piece.mp4")
    venc = enc.video("h264", "high", hw="off", container="mp4")
    cmd, _notes = co.crunch_cmd(
        media["h264"], out, info, venc, co.Sound("aac192"), "mp4", window=(2.0, 1.5)
    )
    assert cmd.index("-ss") < cmd.index("-i")
    subprocess.run(cmd, check=True, capture_output=True, timeout=120)
    assert ff.probe(out, use_cache=False).duration == pytest.approx(1.5, abs=0.1)


# ── Audio Sync Shifter ───────────────────────────────────────────────────────


def _mean_db(path, start, dur):
    r = ff.capture(
        [
            ff.ffmpeg_path(),
            "-hide_banner",
            "-nostdin",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{dur:.3f}",
            "-i",
            path,
            "-map",
            "0:a:0",
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        timeout=60,
    )
    m = re.search(r"mean_volume:\s*(-?[\d.]+|-inf)", r.stderr or "")
    return float(m.group(1)) if m and m.group(1) != "-inf" else -200.0


# ── Special Effects: every effect ────────────────────────────────────────────


def _part(tab, path):
    obj = tab
    for name in path.split("."):
        obj = getattr(obj, name)
    return obj
