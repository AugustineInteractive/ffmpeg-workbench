"""HDR sources stay right whatever tool re-encodes them: kept as 10-bit HDR
when the output codec can carry it, converted to SDR properly otherwise -
never an 8-bit file labelled HDR (which is what every tool used to write)."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core import hdr
from core.hdr_keep import adapt, hdr_tags


def _pq(_path: str) -> str | None:
    return "smpte2084"


def _sdr(_path: str) -> str | None:
    return None


def _cmd(*middle: str) -> list[str]:
    return ["-i", "in.mov", *middle, "out.mp4"]


def test_hevc_output_is_switched_to_ten_bit_and_tagged():
    out = adapt(_cmd("-vf", "crop=100:100", "-c:v", "libx265", "-pix_fmt", "yuv420p"), _pq)
    assert out[out.index("-pix_fmt") + 1] == "yuv420p10le"
    assert out[out.index("-color_trc") + 1] == "smpte2084"
    assert out[-1] == "out.mp4"


def test_nvenc_hevc_gets_p010():
    out = adapt(_cmd("-c:v", "hevc_nvenc", "-pix_fmt", "yuv420p"), _pq)
    assert out[out.index("-pix_fmt") + 1] == "p010le"


def test_h264_with_a_filter_chain_gets_tone_mapped_at_the_end():
    out = adapt(_cmd("-vf", "crop=100:100", "-c:v", "libx264", "-pix_fmt", "yuv420p"), _pq)
    vf = out[out.index("-vf") + 1]
    assert vf.startswith("crop=100:100,") and "tonemap" in vf
    assert out[out.index("-color_trc") + 1] == "bt709"


def test_h264_without_filters_gets_one():
    out = adapt(_cmd("-c:v", "libx264"), _pq)
    assert "tonemap" in out[out.index("-vf") + 1]


def test_filter_complex_output_is_rerouted_through_the_tone_mapping():
    out = adapt(
        _cmd(
            "-filter_complex",
            "[0:v]crop=10:10[v]",
            "-map",
            "[v]",
            "-map",
            "0:a?",
            "-c:v",
            "libx264",
        ),
        _pq,
    )
    graph = out[out.index("-filter_complex") + 1]
    assert graph.startswith("[0:v]crop=10:10[v];[v]") and graph.endswith("[v_sdr]")
    assert out[out.index("-map") + 1] == "[v_sdr]"


def test_vaapi_upload_stays_last():
    out = adapt(_cmd("-vf", "scale=640:-2,format=nv12,hwupload", "-c:v", "h264_vaapi"), _pq)
    vf = out[out.index("-vf") + 1]
    assert vf.endswith("format=nv12,hwupload") and "tonemap" in vf


def test_vaapi_hevc_uploads_ten_bit():
    out = adapt(_cmd("-vf", "format=nv12,hwupload", "-c:v", "hevc_vaapi"), _pq)
    vf = out[out.index("-vf") + 1]
    assert vf.endswith(",format=p010,hwupload") and vf.startswith("setparams=color_primaries")


def test_kept_hdr_is_tagged_in_the_filters():
    """FFmpeg 9.1 ignores -color_trc: the tags go on the frames (setparams), at the end
    of the chain, or on the mapped output of a graph."""
    out = adapt(_cmd("-vf", "crop=100:100", "-c:v", "libx265"), _pq)
    assert out[out.index("-vf") + 1] == f"crop=100:100,{hdr_tags('smpte2084')}"
    out = adapt(_cmd("-c:v", "libsvtav1"), lambda _p: "arib-std-b67")
    assert out[out.index("-vf") + 1] == hdr_tags("arib-std-b67")
    out = adapt(
        _cmd("-filter_complex", "[0:v][0:v]hstack[v]", "-map", "[v]", "-c:v", "libx265"), _pq
    )
    assert out[out.index("-filter_complex") + 1].endswith(f";[v]{hdr_tags('smpte2084')}[v_hdr]")
    assert out[out.index("-map") + 1] == "[v_hdr]"


@pytest.mark.parametrize(
    "middle",
    [
        ("-c:v", "copy"),  # a stream copy
        ("-vn", "-c:a", "aac"),  # audio only
        ("-vf", "zscale=t=linear,tonemap=hable", "-c:v", "libx264"),  # handles HDR itself
        ("-c:v", "libx265", "-pix_fmt", "yuv420p10le"),  # already 10-bit
        ("-c:v", "prores_ks"),  # an intermediate codec keeps what it gets
    ],
)
def test_left_alone(middle):
    cmd = _cmd(*middle)
    assert adapt(list(cmd), _pq) == cmd


def test_sdr_sources_are_untouched():
    cmd = _cmd("-vf", "crop=100:100", "-c:v", "libx264")
    assert adapt(list(cmd), _sdr) == cmd


def test_idempotent():
    once = adapt(_cmd("-c:v", "libx264"), _pq)
    assert adapt(list(once), _pq) == once
    once = adapt(_cmd("-c:v", "libx265"), _pq)
    assert adapt(list(once), _pq) == once


def test_generated_inputs_are_not_probed():
    seen: list[str] = []

    def spy(path: str) -> str | None:
        seen.append(path)
        return None

    adapt(["-f", "lavfi", "-i", "color=black", "-i", "real.mov", "-c:v", "libx264", "o.mp4"], spy)
    assert seen == ["real.mov"]


def test_real_hdr_clip_through_an_ordinary_tool(tmp_path):
    """An HDR10 clip cropped as H.264 comes out SDR; as HEVC, 10-bit HDR10 with
    its mastering information."""
    if (
        "libx265"
        not in subprocess.run(
            [ff.ffmpeg_path(), "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout
    ):
        pytest.skip("no libx265 in this FFmpeg")
    src = str(tmp_path / "hdr10.mp4")
    x265 = (
        "colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc:hdr10=1:log-level=error:"
        "master-display=G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,1):"
        "max-cll=1000,400"
    )
    subprocess.run(
        [
            ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=s=320x240:r=25,format=yuv420p10le", "-t", "1",
            "-c:v", "libx265", "-preset", "ultrafast", "-x265-params", x265,
            "-color_primaries", "bt2020", "-color_trc", "smpte2084", "-colorspace", "bt2020nc", src,
        ],
        check=True,
    )  # fmt: skip
    for codec, want_hdr in (("libx264", False), ("libx265", True)):
        out = str(tmp_path / f"{codec}.mp4")
        cmd = [ff.ffmpeg_path(), "-y", "-i", src, "-vf", "crop=160:120", "-c:v", codec]
        res = ff.run([*cmd, "-preset", "ultrafast", "-pix_fmt", "yuv420p", out])
        assert res.ok, res.error_summary
        info = ff.probe(out, use_cache=False)
        video = info.require_video()
        if want_hdr:
            assert video.pix_fmt == "yuv420p10le" and video.color_transfer == "smpte2084"
            assert hdr.inspect(info, out).mastering_nits == 1000
        else:
            assert video.pix_fmt == "yuv420p" and video.color_transfer == "bt709"
            assert not info.is_hdr


# ── HDR10 metadata (mastering display, MaxCLL/MaxFALL) through every encoder ──

_MASTERING = (
    "master-display=G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,1):"
    "max-cll=1000,400"
)


def _encoders() -> str:
    return subprocess.run(
        [ff.ffmpeg_path(), "-hide_banner", "-encoders"], capture_output=True, text=True, check=False
    ).stdout


@pytest.fixture(scope="module")
def hdr10_clip(tmp_path_factory) -> str:
    """A short HDR10 clip: PQ, BT.2020, mastered for 1000 nits, MaxCLL 1000, MaxFALL 400."""
    if " libx265 " not in _encoders():
        pytest.skip("no libx265 in this FFmpeg")
    src = str(tmp_path_factory.mktemp("hdr10") / "hdr10.mkv")
    x265 = f"colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc:hdr10=1:log-level=error:{_MASTERING}"
    subprocess.run(
        [
            ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=s=320x240:r=25,format=yuv420p10le", "-t", "0.4",
            "-c:v", "libx265", "-preset", "ultrafast", "-x265-params", x265, src,
        ],
        check=True,
    )  # fmt: skip
    return src


def _assert_hdr10(out: str) -> None:
    info = ff.probe(out, use_cache=False)
    video = info.require_video()
    assert video.pix_fmt.endswith("10le") and video.color_transfer == "smpte2084"
    assert video.color_primaries == "bt2020"
    found = hdr.inspect(info, out)
    assert (found.mastering_nits, found.max_cll, found.max_fall) == (1000, 1000, 400)


#: each software encoder of a codec that carries HDR, as the app sets it up (fastest)
_HDR_ENCODES = {
    "libx265": ["-preset", "ultrafast", "-crf", "32", "-x265-params", "log-level=error"],
    "libsvtav1": ["-preset", "12", "-crf", "48"],
    "libaom-av1": ["-cpu-used", "8", "-row-mt", "1", "-crf", "48", "-b:v", "0"],
    "librav1e": ["-speed", "10", "-qp", "160"],
    "libvpx-vp9": ["-deadline", "good", "-cpu-used", "5", "-crf", "45", "-b:v", "0"],
}


@pytest.mark.parametrize(
    ("encoder", "container"),
    [
        ("libx265", "mp4"),
        ("libx265", "mkv"),
        ("libsvtav1", "mp4"),
        ("libsvtav1", "webm"),
        ("libaom-av1", "mkv"),
        ("librav1e", "mp4"),
        ("libvpx-vp9", "webm"),
        ("libvpx-vp9", "mp4"),
    ],
)
def test_hdr10_metadata_survives_every_encoder(hdr10_clip, tmp_path, encoder, container):
    """An ordinary tool's 8-bit command, re-encoding an HDR10 clip: the result is 10-bit
    HDR10 with the source's mastering display and MaxCLL/MaxFALL."""
    if f" {encoder} " not in _encoders():
        pytest.skip(f"no {encoder} in this FFmpeg")
    out = str(tmp_path / f"out.{container}")
    cmd = [ff.ffmpeg_path(), "-y", "-i", hdr10_clip, "-vf", "crop=160:120", "-c:v", encoder]
    res = ff.run([*cmd, *_HDR_ENCODES[encoder], "-pix_fmt", "yuv420p", out])
    assert res.ok, res.error_summary
    _assert_hdr10(out)


def test_hdr10_survives_a_graph_that_joins_pictures(hdr10_clip, tmp_path):
    """hstack (Side by Side, grids) leaves the frames untagged, and FFmpeg 9.1 ignores
    -color_trc: without the tags in the filters the HDR10 file was read as SDR."""
    out = str(tmp_path / "joined.mp4")
    graph = "[0:v][1:v]hstack[v]"
    cmd = [ff.ffmpeg_path(), "-y", "-i", hdr10_clip, "-i", hdr10_clip, "-filter_complex", graph]
    res = ff.run([*cmd, "-map", "[v]", "-c:v", "libx265", *_HDR_ENCODES["libx265"][:-2], out])
    assert res.ok, res.error_summary
    _assert_hdr10(out)


def test_hdr10_survives_a_stream_copy(hdr10_clip, tmp_path):
    out = str(tmp_path / "copied.mp4")
    res = ff.run([ff.ffmpeg_path(), "-y", "-i", hdr10_clip, "-c", "copy", "-tag:v", "hvc1", out])
    assert res.ok, res.error_summary
    _assert_hdr10(out)
