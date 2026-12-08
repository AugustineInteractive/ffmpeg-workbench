"""Quick adjustments (the All-in-One Builder's own step): combined sections make one correct command."""

from core.ops import all_in_one as aio


def test_codec_args_per_family():
    nv = aio.video_codec_args("h264_nvenc", "20", "slow", "mp4")
    assert "p6" in nv and "-cq" in nv and "slow" not in nv
    x = aio.video_codec_args("libx265", "22", "medium", "mp4")
    assert x[-2:] == ["-tag:v", "hvc1"]
    assert aio.codec_container("prores_ks", "/a/b.mp4") == "/a/b.mov"
