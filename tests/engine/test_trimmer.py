"""Quick Trimmer: lossless cuts start A/V together; accurate cuts are frame-exact."""

import pytest

from core.ops import trim


@pytest.mark.ffmpeg
def test_keyframe_lookup(media):
    # test clip has a keyframe every 30 frames (1 s)
    assert trim.keyframe_at_or_before(media["h264"], 1.5) == pytest.approx(1.0, abs=0.04)
    assert trim.keyframe_at_or_before(media["h264"], 0.2) == pytest.approx(0.0, abs=0.04)


@pytest.mark.ffmpeg
def test_cut_out_at_the_start_or_end_and_fades(media):
    cmd, left = trim.cut_out_cmd(
        media["h264"], (0.0, 2.0), 6.0, "x.mp4", "mp4", "18", has_audio=True
    )
    assert left == pytest.approx(4.0) and "concat=n=1" in " ".join(cmd)
    with pytest.raises(ValueError):
        trim.cut_out_cmd(media["h264"], (0.0, 6.0), 6.0, "x.mp4", "mp4", "18", has_audio=True)
    vf, af = trim.fades(4.0, 0.5)
    assert "fade=t=out:st=3.500" in vf and "afade=t=in" in af
    assert trim.fades(4.0, 0) == ("", "")
