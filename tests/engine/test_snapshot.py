"""Snapshot (save a frame as a picture) and , / . frame stepping."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import snapshot


def _make(src, out, *args):
    r = subprocess.run(
        [
            ff.ffmpeg_path(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            src,
            "-t",
            "1",
            *args,
            "-an",
            out,
        ],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    return ff.probe(out, use_cache=False)


def test_frame_name():
    assert snapshot.frame_name("/x/my clip.mp4", 62.3456) == "my clip 00-01-02.346.png"
    assert snapshot.frame_name("a.mkv", 3725.0) == "a 01-02-05.000.png"


@pytest.mark.ffmpeg
def test_chain_defaults(media):
    info = ff.probe(media["h264"])
    chain = snapshot.build_chain(info)
    assert "in_color_matrix=bt709" in chain and "out_range=pc" in chain  # HD matrix, full range
    assert "full_chroma_int" in chain and chain.endswith("format=rgb24")
    assert "scale=1280:720" in chain
    assert "bwdif" not in chain and "zscale" not in chain and "cas" not in chain
    plain = snapshot.build_chain(
        info,
        snapshot.Picture(
            accurate=False, size="double", sharpen=0.6, deep=True, brightness=0.1, denoise=4
        ),
    )
    assert "scale=2560:1440,format=gbrp16le" in plain and "cas=strength=0.6" in plain
    assert "eq=brightness=0.1" in plain and "hqdn3d" in plain and plain.endswith("format=rgb48be")


@pytest.mark.ffmpeg
def test_chain_handles_interlaced_anamorphic_and_hdr(media, tmp_path):
    inter = _make(
        media["h264"],
        str(tmp_path / "i.mp4"),
        "-vf",
        "scale=720:576,setsar=64/45",
        "-flags",
        "+ilme+ildct",
        "-field_order",
        "tt",
        "-c:v",
        "libx264",
        "-x264-params",
        "interlaced=1",
    )
    chain = snapshot.build_chain(inter)
    assert "bwdif" in chain
    assert "scale=1024:576" in chain  # square pixels
    assert "scale=720:576" in snapshot.build_chain(
        inter, snapshot.Picture(square_pixels=False, deinterlace=False)
    )
    assert "in_color_matrix=bt601" in chain  # SD, untagged
    pq = _make(
        media["h264"],
        str(tmp_path / "pq.mp4"),
        "-c:v",
        "libx265",
        "-pix_fmt",
        "yuv420p10le",
        "-x265-params",
        "log-level=error:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc",
        "-color_primaries",
        "bt2020",
        "-color_trc",
        "smpte2084",
        "-colorspace",
        "bt2020nc",
    )
    assert pq.is_hdr
    chain = snapshot.build_chain(pq)
    assert "tonemap" in chain and "in_color_matrix=bt709" in chain  # tone-mapped to SDR first
    assert "tonemap" not in snapshot.build_chain(pq, snapshot.Picture(tonemap=False))
    out = str(tmp_path / "pq.png")
    r = subprocess.run(
        snapshot.save_command(pq.path, 0.2, chain, out), capture_output=True, text=True
    )
    assert r.returncode == 0, r.stderr


def _rgb(path_or_cmd) -> bytes:
    r = subprocess.run(path_or_cmd, capture_output=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


# ── Sharpest nearby ──────────────────────────────────────────────────────────


def test_blur_is_read_per_frame_from_the_log():
    log = [
        "[Parsed_metadata_2 @ 0x1] frame:0    pts:0       pts_time:0",
        "[Parsed_metadata_2 @ 0x1] lavfi.blur=14.1",
        "[Parsed_metadata_2 @ 0x1] frame:1    pts:512     pts_time:0.04",
        "[Parsed_metadata_2 @ 0x1] lavfi.blur=5.2",
        "something else",
    ]
    assert snapshot.parse_blur(log, 10.0) == [(10.0, 14.1), (10.04, 5.2)]
    assert snapshot.parse_blur([], 0.0) == []


def test_the_sharpest_frame_wins_and_a_sharp_enough_one_stays():
    scores = [(1.0, 9.0), (1.1, 4.0), (1.2, 8.0), (1.5, 4.05)]
    assert snapshot.sharpest(scores, 1.2) == 1.1  # the least blur
    assert snapshot.sharpest(scores, 1.45) == 1.5  # as sharp (within 3 %) and nearer
    assert snapshot.sharpest([(1.0, 5.0), (1.04, 4.9)], 1.0) == 1.0  # no point moving
    assert snapshot.sharpest([], 1.0) is None


@pytest.fixture
def mostly_blurred(tmp_path):
    """4 s at 25 fps, blurred except frames 40 to 45 (1.6 s to 1.8 s)."""
    path = str(tmp_path / "blurred.mp4")
    graph = "[0]split[a][b];[b]gblur=sigma=6[bl];[bl][a]overlay=enable='between(n,40,45)'"
    head = [ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi"]
    cmd = [*head, "-i", "testsrc2=s=640x360:r=25:d=4", "-filter_complex", graph]
    r = subprocess.run(
        [*cmd, "-c:v", "libx264", "-pix_fmt", "yuv420p", path], capture_output=True, text=True
    )
    assert r.returncode == 0, r.stderr
    return path


@pytest.mark.ffmpeg
def test_blurdetect_finds_the_sharp_frames(mostly_blurred):
    from core import proc

    cmd = snapshot.sharpness_cmd(mostly_blurred, 1.2, 1.0)
    log = proc.run(cmd, timeout=60, merge_stderr=True).stdout.splitlines()
    scores = snapshot.parse_blur(log, 1.2)
    assert 25 <= len(scores) <= 26  # one second at 25 fps, both ends
    best = snapshot.sharpest(scores, 1.3)
    assert best is not None and 1.6 - 1e-3 <= best <= 1.8 + 1e-3
