"""core/ops/scopes.view_chain: the scopes as the Qt window draws them."""

from __future__ import annotations

import struct
import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import scopes as sc


def test_view_chains_draw_from_ten_bits_at_the_scopes_aspect():
    wave = sc.view_chain("waveform")
    assert wave.startswith("format=yuv444p10le,waveform=") and ":i=0.32" in wave
    assert wave.endswith("scale=1280:720:flags=area,setsar=1")
    assert sc.view_chain("waveform", 400, 400).endswith("scale=400:224:flags=area,setsar=1")
    assert sc.view_chain("parade").startswith("format=gbrp10le,waveform=")
    assert "format=gbrp," not in sc.view_chain("histogram")
    assert sc.view_chain("vectorscope", 1000, 800).endswith("scale=800:800:flags=area,setsar=1")
    assert sc.view_chain("falsecolor") == sc.SCOPES["falsecolor"].chain  # the picture's own size


@pytest.mark.ffmpeg
@pytest.mark.parametrize("key", list(sc.SCOPES))
def test_each_view_chain_makes_a_picture(media, tmp_path, key):
    out = tmp_path / f"{key}.png"
    subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-ss", "1", "-i", media["h264"], "-frames:v", "1",
         "-vf", sc.view_chain(key, 640, 640), "-y", str(out)],
        check=True, timeout=60,
    )  # fmt: skip
    w, h = struct.unpack(">II", out.read_bytes()[16:24])
    aspect = sc.SCOPES[key].aspect
    if aspect is not None:
        assert (w, h) == (640, round(640 / aspect / 2) * 2)
