"""1.4.6 additions to the cutting room (group a): the command builders, checked
on their own and by rendering with the real FFmpeg."""

from __future__ import annotations

import pytest

from core import encoders as enc
from core import ffmpeg as ff
from core.ops import crossfader as xf


def _luma(path: str, at: float) -> float:
    """The average brightness (0-255) of the frame at *at* seconds."""
    r = ff.capture(
        [
            ff.ffmpeg_path(),
            "-hide_banner",
            "-nostdin",
            "-ss",
            f"{at:.3f}",
            "-i",
            path,
            "-frames:v",
            "1",
            "-vf",
            "signalstats,metadata=print:file=-",
            "-f",
            "null",
            "-",
        ],
        timeout=60,
    )
    return float(r.stdout.split("lavfi.signalstats.YAVG=")[1].split()[0])


def _mean_db(path: str, start: float, dur: float) -> float:
    """The mean loudness (dB) of *dur* seconds of sound from *start*."""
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
    return float(r.stderr.split("mean_volume:")[1].split("dB")[0])


# ── Crossfader: fade the ends ────────────────────────────────────────────────


def _xf_clips(media: dict[str, str]) -> list[xf.Clip]:
    return [xf.Clip.from_info(ff.probe(media[n])) for n in ("h264", "h264_b")]


@pytest.mark.ffmpeg
def test_crossfader_without_end_fades_builds_the_same_command(media):
    argv, _ = xf.build_command(_xf_clips(media), "o.mp4", xf.Crossfade(1.0))
    graph = argv[argv.index("-filter_complex") + 1]
    assert "fade=t=in" not in graph and "afade=t=in:st=0" not in graph
    assert graph.count("[aout]") == 1 and "acrossfade" in graph


@pytest.mark.ffmpeg
def test_crossfader_end_fades_cover_the_whole_result(media):
    clips = _xf_clips(media)
    argv, seconds = xf.build_command(clips, "o.mp4", xf.Crossfade(1.0, ends=1.5))
    graph = argv[argv.index("-filter_complex") + 1]
    out_at = seconds - 1.5
    assert f"fade=t=in:st=0:d=1.500,fade=t=out:st={out_at:.3f}:d=1.500" in graph
    assert f"afade=t=in:st=0:d=1.500,afade=t=out:st={out_at:.3f}:d=1.500[aout]" in graph
    # never longer than half the result
    argv, seconds = xf.build_command(clips, "o.mp4", xf.Crossfade(1.0, ends=60))
    graph = argv[argv.index("-filter_complex") + 1]
    assert f"fade=t=in:st=0:d={seconds / 2:.3f}" in graph


@pytest.mark.ffmpeg
def test_crossfader_end_fades_render_black_and_silent_edges(media, outdir):
    out = str(outdir / "ends.mp4")
    venc = enc.video("h264", "low", speed="fastest", hw="off", container="mp4")
    argv, seconds = xf.build_command(_xf_clips(media), out, xf.Crossfade(1.0, ends=1.0), venc=venc)
    assert ff.run(argv, duration=seconds).ok
    assert _luma(out, 0.0) < 25  # black at the start...
    assert _luma(out, seconds / 2) > 60  # ...the picture in the middle...
    assert _luma(out, seconds - 0.05) < 40  # ...and black again at the end
    assert _mean_db(out, 0.0, 0.1) < _mean_db(out, 4.0, 1.0) - 15
