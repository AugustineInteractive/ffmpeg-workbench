"""1.4.6 additions to the audio tools, part 2 (the engine side): an effect only
between two times (Voice Changer, Laugh Track Remover), ..."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import audio_span
from core.ops import voiceover as vo


def levels(path: str, step: float = 0.25, pre: str = "") -> list[float]:
    """RMS level (dB) of every *step* seconds of *path*'s first sound track
    (through filter *pre* first, if given)."""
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
            f"{pre + ',' if pre else ''}asetnsamples=n={round(rate * step)},astats=metadata=1:reset=1,"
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


# ── TTS Voice-Over: the video's sound ducked under the voice ────────────────


def test_speaking_spans_and_duck_gain():
    log = [
        "[silencedetect @ 0x1] silence_start: 1.5",
        "[silencedetect @ 0x1] silence_end: 3 | silence_duration: 1.5",
        "[silencedetect @ 0x1] silence_start: 4.25",
    ]
    assert vo.speaking(log, 5.0) == [(0.0, 1.5), (3.0, 4.25)]
    assert vo.speaking(log, 5.0, shift=2.0) == [(2.0, 3.5), (5.0, 6.25)]
    lead = ["silence_start: 0", "silence_end: 0.5 | silence_duration: 0.5"]
    assert vo.speaking(lead, 2.0) == [(0.5, 2.0)]
    assert vo.speaking([], 2.0) == [(0.0, 2.0)]
    assert vo.duck_filters([], 0.3) == []
    gain = vo.duck_filters([(2.0, 3.0)], 0.25)
    assert gain == [
        "asetnsamples=n=1024:p=0",
        "volume='1-0.750*clip(min(t-1.750,3.250-t)/0.25,0,1)':eval=frame",
    ]


@pytest.mark.ffmpeg
def test_ducked_voiceover_lowers_the_video_only_while_speaking(media, tmp_path):
    speech = str(tmp_path / "speech.wav")
    subprocess.run(  # "speaks" (1 kHz) for 1.5 s, pauses 2 s, speaks 1 s
        [
            ff.ffmpeg_path(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=1000:d=1.5,apad=pad_dur=2[a];sine=1000:d=1[b];[a][b]concat=n=2:v=0:a=1",
            speech,
        ],
        check=True,
    )
    log = subprocess.run(vo.pauses_cmd(speech), capture_output=True, text=True).stderr
    spoken = vo.speaking(log.splitlines(), ff.duration_of(speech), shift=0.5)
    assert [(round(a, 1), round(b, 1)) for a, b in spoken] == [(0.5, 2.0), (4.0, 5.0)]
    p = vo.Placement(
        video=True,
        pads=(0.0, 0.0),
        offset=0.5,
        volume=1.0,
        normalise=False,
        original_volume=0.1,
        duck=True,
    )
    out = str(tmp_path / "ducked.mp4")
    info = ff.probe(media["h264"])  # 6 s of 440 Hz
    cmd, _ = vo.voiceover_cmd(speech, out, media["h264"], info, p, spoken)
    subprocess.run(cmd, check=True, capture_output=True)
    tone = levels(out, 0.5, pre="bandpass=f=440:w=40,bandpass=f=440:w=40")
    full = tone[11]  # after the voice (it ducks 0.25 s ahead, so not the start)
    assert all(v < full - 12 for v in tone[2:4])  # 1-2 s: speaking
    assert all(abs(v - full) < 1.5 for v in tone[5:7])  # 2.5-3.5 s: the pause
    assert all(v < full - 12 for v in tone[8:10])  # 4-5 s: speaking again


# ── Waveform Editor: bleeps, and the selection heard with its regions ───────


def test_waveform_bleep_and_preview_filters():
    from core.ops import waveform as wf

    f = wf.region_filter([(1.0, 2.0, "bleep", 0.0)])
    inside = "clip(min(t-1.000,2.000-t)/0.02,0,1)"
    assert f == (
        f"asetnsamples=n=256:p=0,volume='1+(0.000000-1)*{inside}':eval=frame,"
        f"aeval=exprs='val(ch)+0.25*sin(2*PI*1000*t)*{inside}':c=same"
    )
    regions = [(1.0, 2.0, "mute", 0.0), (5.0, 6.0, "boost", 6.0), (9.0, 9.5, "duck", 6.0)]
    heard = wf.preview_filter(regions, 4.0, 8.0)  # only the boost touches 4-8 s
    assert heard == wf.region_filter([(1.0, 2.0, "boost", 6.0)])
    assert wf.preview_filter(regions, 2.5, 4.5) == ""


# ── Music Ducker: the music started later in the track, faded in and out ────


def test_ducker_music_start_and_fades():
    from core.ops import duck as dk

    plain = dk.Ducking()
    assert dk.music_fades(plain, 10) == ""
    graph, _ = dk.duck_graph(plain, 10)
    assert "afade" not in graph  # as before
    assert "-ss" not in dk.duck_cmd("v.mp4", "m.mp3", "o.mp4", 10, plain)
    d = dk.Ducking(music_start=12.5, fade_in=2, fade_out=3, loop_music=True)
    assert dk.music_fades(d, 10) == ",afade=t=in:st=0:d=2.000,afade=t=out:st=7.000:d=3.000"
    assert dk.music_fades(dk.Ducking(fade_in=9, fade_out=9), 4) == (
        ",afade=t=in:st=0:d=2.000,afade=t=out:st=2.000:d=2.000"  # half the video each at most
    )
    cmd = dk.duck_cmd("v.mp4", "m.mp3", "o.mp4", 10, d)
    assert cmd[cmd.index("m.mp3") - 5 : cmd.index("m.mp3")] == [
        "-stream_loop",
        "-1",
        "-ss",
        "12.500",
        "-i",
    ]
    graph, _ = dk.duck_graph(d, 10)
    assert "apad=whole_dur=10.000,atrim=duration=10.000,afade=t=in" in graph
    assert dk.Ducking(music_start=-1, fade_in=-2).clamped().music_start == 0.0
