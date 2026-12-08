"""core.concat + Batch Joiner, Splicer and Multi-Splitter end to end."""

import pytest

from core import concat
from core import ffmpeg as ff


@pytest.mark.ffmpeg
def test_copy_compatibility(media):
    same = [ff.probe(media["h264"]), ff.probe(media["nasty"])]
    assert concat.copy_compatibility(same) == []
    diff = concat.copy_compatibility([ff.probe(media["h264"]), ff.probe(media["h264_1080p25"])])
    assert diff and "size" in diff[0] and "frame rate" in diff[0]
    assert concat.copy_compatibility([ff.probe(media["h264"]), ff.probe(media["vertical_noaudio"])])


@pytest.mark.ffmpeg
def test_filter_join_normalises_and_fills_silence(media, outdir):
    pieces = [
        concat.Piece.of(media["h264"], 1.0, 3.0),
        concat.Piece.of(media["vertical_noaudio"], 0, 2.0),
        concat.Piece.of(media["hevc10"], 2.0, None),
    ]
    out = str(outdir / "j.mp4")
    cmd, seconds = concat.filter_join_command(pieces, out)
    assert seconds == pytest.approx(7.0, abs=0.05)
    res = ff.run(cmd, duration=seconds)
    assert res.ok, res.error_summary
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(7.0, abs=0.15)
    assert (info.width, info.height) == (1280, 720) and info.has_audio
    assert abs(info.require_video().duration - info.require_audio().duration) < 0.1


def test_splitter_parts_cover_the_whole_video():
    from core.ops import splitter as sp

    parts = sp.equal_parts(10.0, 4)
    assert parts[0] == (0.0, 2.5) and parts[-1] == (7.5, 10.0) and len(parts) == 4
    assert sp.every(10.0, 3) == [(0.0, 3.0), (3.0, 6.0), (6.0, 9.0), (9.0, 10.0)]
    with pytest.raises(ValueError):
        sp.every(3600.0, 10)  # 360 clips: more than MAX_CLIPS
