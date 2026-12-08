"""Upscaling shaders (FSR, NIS, ArtCNN, Anime4K) in the Resolution Scaler: graphs, colours, tags."""

import json
import subprocess

import pytest

from core import ffmpeg as ff
from core import filters as fl
from core import upscale

needs_gpu = pytest.mark.skipif(
    not (fl.vulkan_ok() and upscale.available()),
    reason="needs a Vulkan GPU and the bundled shaders",
)


def test_plane_graph_keeps_colour_out_of_libplacebo():
    g = upscale.plane_graph(
        (1280, 720), tags={"range": "tv", "primaries": "bt709", "trc": "bt709", "space": "bt709"}
    )
    assert g.startswith("format=yuv420p,extractplanes=y+u+v[y][u][v];")
    assert "[y]setparams=range=pc,libplacebo=w=1280:h=720" in g and ":range=pc:format=gray[Y]" in g
    assert "[u]scale=640:360:flags=lanczos[U]" in g and "mergeplanes=0x001020:yuv420p" in g
    assert g.endswith("setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709")
    deep = upscale.plane_graph((1920, 1080), deep=True)
    assert (
        "format=gray10le[Y]" in deep
        and "yuv420p10le" in deep
        and deep.endswith(
            "setparams=range=unknown:color_primaries=unknown:color_trc=unknown:colorspace=unknown"
        )
    )


@pytest.fixture(scope="module")
def small(media, tmp_path_factory):
    """The 1280x720 test pattern made 640x360, one copy untagged and one tagged BT.709."""
    d = tmp_path_factory.mktemp("small")
    plain, tagged = str(d / "small.mp4"), str(d / "small709.mp4")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-v",
            "error",
            "-i",
            media["h264"],
            "-t",
            "2",
            "-vf",
            "scale=640:360:flags=area",
            "-c:v",
            "libx264",
            "-crf",
            "8",
            "-c:a",
            "aac",
            plain,
        ]
    )
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-v",
            "error",
            "-i",
            plain,
            "-c",
            "copy",
            "-bsf:v",
            "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
            tagged,
        ]
    )
    return {"plain": plain, "tagged": tagged}


def _flat_yuv(path, x=1100, y=400):
    r = subprocess.run(
        [
            ff.ffmpeg_path(),
            "-v",
            "error",
            "-i",
            path,
            "-frames:v",
            "1",
            "-vf",
            f"crop=32:32:{x}:{y},signalstats,metadata=print:file=-",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    vals = {}
    for key in ("YAVG", "UAVG", "VAVG"):
        vals[key] = float(r.stdout.split(f"lavfi.signalstats.{key}=")[1].split()[0])
    return vals


def _tags(path):
    r = subprocess.run(
        [
            ff.ffprobe_path(),
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=color_space,color_primaries,color_transfer",
            "-of",
            "json",
            path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(r.stdout)["streams"][0]


@needs_gpu
@pytest.mark.ffmpeg
def test_cli_scale_with_shader(capsys, small, outdir):
    from core import cli

    assert (
        cli.main(
            [
                "scale",
                small["plain"],
                "--factor",
                "2",
                "--method",
                "nis",
                "-o",
                str(outdir / "nis.mp4"),
                "--json",
            ]
        )
        == 0
    )
    res = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert "1280x720" in res["video"]
