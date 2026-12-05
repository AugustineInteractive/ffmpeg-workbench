"""1.4.6 additions to the audio tools, part 2 (the engine side): an effect only
between two times (Voice Changer, Laugh Track Remover), ..."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import audio_span


def levels(path: str, step: float = 0.25) -> list[float]:
    """RMS level (dB) of every *step* seconds of *path*'s first sound track."""
    rate = ff.probe(path, use_cache=False).require_audio().sample_rate or 48000
    r = subprocess.run(
        [
            ff.ffmpeg_path(),
            "-hide_banner",
            "-nostats",
            "-i",
            path,
            "-map",
            "0:a:0",
            "-af",
            f"asetnsamples=n={round(rate * step)},astats=metadata=1:reset=1,"
            "ametadata=print:key=lavfi.astats.Overall.RMS_level",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return [
        float(line.rsplit("=", 1)[1])
        for line in r.stderr.splitlines()
        if "lavfi.astats.Overall.RMS_level=" in line
    ]


def tone(path: str, seconds: float = 4.0, freq: int = 150, rate: int = 44100) -> str:
    subprocess.run(
        [
            ff.ffmpeg_path(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine={freq}:d={seconds}:sample_rate={rate},aformat=channel_layouts=stereo",
            path,
        ],
        check=True,
    )
    return path


# ── an effect only between two times ────────────────────────────────────────


def test_span_weight_and_graph():
    assert audio_span.weight(1, 2) == "clip(min(t-1.000,2.000-t)/0.05,0,1)"
    assert audio_span.weight(1.5, None) == "clip((t-1.500)/0.05,0,1)"
    assert audio_span.only_between("anull", 1, 2, rate=48000) == "anull"
    g = audio_span.only_between("highpass=f=400", 1, 2, rate=44100, layout="stereo", tag="x")
    assert g.startswith("asetnsamples=n=256:p=0,asplit=2[x_dry][x_wet];")
    assert "[x_wet]highpass=f=400,aresample=44100,aformat=channel_layouts=stereo," in g
    assert g.endswith("[x_d][x_w]amix=inputs=2:normalize=0:duration=first")
    assert audio_span.shifted(3, 5, 2) == (1, 3) and audio_span.shifted(3, None, 1) == (2, None)


@pytest.mark.ffmpeg
def test_span_changes_only_its_part(tmp_path):
    src = tone(str(tmp_path / "tone.wav"))
    out = str(tmp_path / "out.wav")
    # a filter that resamples (as the Telephone voice does) mustn't pull the rest down
    chain = "highpass=f=400,highpass=f=400,aformat=sample_rates=8000,aresample=48000"
    af = audio_span.only_between(chain, 1.0, 2.0, rate=44100)
    subprocess.run(
        [ff.ffmpeg_path(), "-loglevel", "error", "-y", "-i", src, "-af", af, out], check=True
    )
    info = ff.probe(out, use_cache=False)
    assert info.require_audio().sample_rate == 44100
    assert info.duration == pytest.approx(4.0, abs=0.05)
    lv = levels(out)  # quarter seconds
    before, inside, after = lv[0:4], lv[5:8], lv[9:16]
    assert all(abs(v - lv[0]) < 0.5 for v in before + after)
    assert all(v < lv[0] - 10 for v in inside)


def test_laugh_track_only_between():
    from core.ops import laugh_track as lt

    everywhere = lt.filter_chain(lt.Cleanup())
    assert everywhere is not None and "asplit" not in everywhere  # as before
    part = lt.filter_chain(lt.Cleanup(between=(60.0, 1200.0), rate=44100))
    assert part is not None and part.startswith("asetnsamples=n=256:p=0,asplit=2[lt_dry][lt_wet]")
    assert f"[lt_wet]{everywhere},aresample=44100," in part
    assert "min(t-60.000,1200.000-t)" in part
    surround = lt.filter_chain(lt.Cleanup(channels=6, between=(5.0, None)))
    assert surround is not None and "aformat=channel_layouts=stereo" in surround
    nothing = lt.Cleanup(profile=False, centre=False, eq=False, between=(1, 2))
    assert lt.filter_chain(nothing) is None
