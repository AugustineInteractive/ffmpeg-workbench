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


# ── Karaoke Generator: two lines, the next one shown while this one is sung ─


def _lyrics():
    from core.ops import karaoke as ko

    def line(text, a, b):
        words = text.split()
        step = (b - a) / len(words)
        return ko.Line(
            a,
            b,
            text,
            [ko.Word(" " + w, a + i * step, a + (i + 1) * step) for i, w in enumerate(words)],
        )

    return [
        line("one two three", 2.0, 4.0),
        line("four five six", 4.5, 6.0),
        line("seven eight", 6.5, 8.0),
        line("nine ten", 20.0, 22.0),
    ]


def test_karaoke_two_lines_timing(tmp_path):
    from core.ops import karaoke as ko

    assert ko.shown_from([(2, 4), (4.5, 6), (6.5, 8), (20, 22)]) == [0.0, 0.0, 4.0, 12.0]
    assert ko.shown_from([(0.5, 1)]) == [0.0]
    one = tmp_path / "one.ass"
    ko.build_ass(_lyrics(), str(one), 40, "&H0000FF00", "&H0000FFFF")
    text = one.read_text(encoding="utf-8")
    assert "KaraokeTop" not in text and "\\k" + "0" not in text  # one line: as before
    assert "Dialogue: 0,0:00:02.00,0:00:04.00,Karaoke,,0,0,0,,{\\kf67}one" in text
    two = tmp_path / "two.ass"
    assert ko.build_ass(_lyrics(), str(two), 40, "&H0000FF00", "&H0000FFFF", two_lines=True) == 4
    events = [e for e in two.read_text(encoding="utf-8").splitlines() if e.startswith("Dialogue")]
    assert [e.split(",")[1:4] for e in events] == [
        ["0:00:00.00", "0:00:04.00", "KaraokeTop"],  # with the next line, 2 s early
        ["0:00:00.00", "0:00:06.00", "Karaoke"],
        ["0:00:04.00", "0:00:08.00", "KaraokeTop"],  # once the line above is sung
        ["0:00:12.00", "0:00:22.00", "Karaoke"],  # no more than 8 s early
    ]
    # the sweep still starts when the line is sung: a wait of (start - shown)
    assert events[0].endswith(",{\\k200}{\\kf67}one{\\kf67} two{\\kf67} three")
    assert ",{\\k450}{\\kf50}four" in events[1]
    assert "Style: KaraokeTop,Montserrat,40,&H0000FF00,&H0000FFFF," in two.read_text("utf-8")


def _lit_rows(ass_file, at):
    """Which rows of a 640x360 frame at *at* seconds have lyrics on them."""
    from core import ass

    raw = subprocess.run(
        [
            ff.ffmpeg_path(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s=640x360:d=3",
            "-vf",
            ass.subtitles_filter(ass_file) + ",format=gray",
            "-ss",
            str(at),
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-",
        ],
        capture_output=True,
        check=True,
    ).stdout
    return [y for y in range(360) if max(raw[y * 640 : (y + 1) * 640]) > 128]


@pytest.mark.ffmpeg
def test_karaoke_two_lines_render(tmp_path):
    from core.ops import karaoke as ko

    one, two = str(tmp_path / "one.ass"), str(tmp_path / "two.ass")
    args = (40, "&H0000FF00", "&H0000FFFF", 640, 360)
    ko.build_ass(_lyrics(), one, *args)
    ko.build_ass(_lyrics(), two, *args, two_lines=True)
    assert _lit_rows(one, 1.0) == []  # one line at a time: nothing before it is sung
    rows = _lit_rows(two, 1.0)  # two: both lines waiting, one above the other
    assert rows and min(rows) < 360 - 40 - 54 and max(rows) > 360 - 40 - 40
    gap = [y for y in range(min(rows), max(rows)) if y not in rows]
    assert gap  # two rows of text, not one


# ── Audio Converter: faster or slower, the pitch kept ───────────────────────


def test_converter_speed_chain_and_lengths():
    from core.ops import audio_export as ae

    plain = ae.Export(fmt=ae.AudioFormat.WAV, fade_out=2)
    assert ae.base_chain(plain, 10.0) == ["afade=t=out:st=8.000:d=2.000"]  # as before
    fast = ae.Export(fmt=ae.AudioFormat.MP3, speed=2.0, fade_in=1, fade_out=2, size_bytes=1e6)
    chain = ae.base_chain(fast, 10.0, (1.0, 9.0))
    assert chain == [
        "atrim=start=1.000:end=9.000",
        "asetpts=PTS-STARTPTS",
        "atempo=2.000000",
        "afade=t=in:st=0:d=1.000",
        "afade=t=out:st=2.000:d=2.000",  # 8 s at twice the speed: 4 s long
    ]
    assert ae.base_chain(ae.Export(fmt=ae.AudioFormat.WAV, speed=0.25), 4.0) == [
        "atempo=0.5,atempo=0.500000"
    ]
    assert fast.played(60) == 30
    # a size limit is worked out from the length heard: half as long, twice the bitrate
    assert ae.codec_args(fast, fast.played(60)) == ["-c:a", "libmp3lame", "-b:a", "258k"]


# ── MIDIfier: a melody, one note at a time ──────────────────────────────────


def test_midi_melody_keeps_the_strongest_note():
    from core import midi

    levels = [[-100.0] * 40 for _ in range(midi.N_BINS)]
    for f in range(10, 30):
        levels[36][f] = -10.0  # C4, loud
        levels[43][f] = -20.0  # G4, quieter (an overtone, or a second voice)
    both = midi.transcribe(levels, threshold=0.5, min_dur=0.05)
    assert sorted(n[0] for n in both) == [60, 67]  # as before: chords
    one = midi.transcribe(levels, threshold=0.5, min_dur=0.05, melody=True)
    assert [n[0] for n in one] == [60]


@pytest.mark.ffmpeg
def test_midi_melody_from_a_real_recording(tmp_path):
    from core import midi

    src = str(tmp_path / "with_overtone.wav")  # A3 with a strong fifth above it
    subprocess.run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "aevalsrc='0.5*sin(2*PI*220*t)+0.3*sin(2*PI*329.63*t)':d=1.5:s=44100",
            src,
        ],
        check=True,
    )
    (tmp_path / "graph.txt").write_text(midi.analysis_graph(), encoding="utf-8")
    subprocess.run(
        midi.analysis_cmd(src, "graph.txt"), cwd=tmp_path, check=True, capture_output=True
    )
    levels = midi.read_levels(str(tmp_path))
    chords = {n[0] for n in midi.transcribe(levels, threshold=0.5)}
    melody = {n[0] for n in midi.transcribe(levels, threshold=0.5, melody=True)}
    assert {57, 64} <= chords  # A3 and E4
    assert melody == {57}
