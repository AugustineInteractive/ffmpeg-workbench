"""Audio tools, part 2: Dynamics, Mixer, Ducker, Voice Isolation, Laugh Track, TTS."""

import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import audio_export as ae
from core.ops import voiceover as vo
from core.ops import waveform as wf


def _volume(path):
    """(mean, max) dB of the first audio stream."""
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
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    )
    mean = float(r.stderr.split("mean_volume:")[1].split("dB")[0])
    peak = float(r.stderr.split("max_volume:")[1].split("dB")[0])
    return mean, peak


def test_laugh_track_settings_all_reach_the_filters():
    from core.ops import laugh_track as lt

    plain = lt.filter_chain(lt.Cleanup())
    assert plain is not None and "equalizer=f=2650:t=h:w=4700" in plain  # as before
    assert "asendcmd" not in plain and "afftdn=" in plain
    learnt = lt.filter_chain(lt.Cleanup(sample=(2.0, 5.5)))
    assert learnt is not None and "2.000 afftdn@laugh sn start;5.500 afftdn@laugh sn stop" in learnt
    band = lt.filter_chain(lt.Cleanup(eq_band=(200, 4000)))
    assert band is not None and "equalizer=f=2100:t=h:w=3800" in band
    stereo = lt.filter_chain(lt.Cleanup(centre_only=True))
    assert stereo is not None and "c0=0.5*c0+0.5*c1" in stereo
    surround = lt.filter_chain(lt.Cleanup(centre_only=True, channels=6))
    assert surround is not None and "pan=stereo|c0=FC|c1=FC" in surround


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_tts_build_cmd_video_keeps_length(media, outdir, tmp_path):
    """The spoken track is placed at the start time and the video keeps its full length."""
    speech = str(tmp_path / "speech.wav")
    subprocess.run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=f=440:d=1.5",
            "-ac",
            "1",
            speech,
        ],
        check=True,
    )
    info = ff.probe(media["h264"])
    for mix in ("mix", "replace"):
        out = str(outdir / f"tts_{mix}.mp4")
        placement = vo.Placement(
            video=True,
            pads=(0.0, 0.3),
            offset=2.0,
            volume=1.0,
            normalise=False,
            replace=mix == "replace",
            original_volume=0.5,
        )
        cmd, _dur = vo.voiceover_cmd(speech, out, media["h264"], info, placement)
        subprocess.run(cmd, check=True, capture_output=True)
        res = ff.probe(out, use_cache=False)
        assert res.duration == pytest.approx(info.duration, abs=0.15)
        # silent before the 2 s start in replace mode
        if mix == "replace":
            head = str(tmp_path / "head.wav")
            subprocess.run(
                [ff.ffmpeg_path(), "-y", "-loglevel", "error", "-i", out, "-t", "1.8", "-vn", head],
                check=True,
            )
            assert _volume(head)[1] < -60


def test_converter_helpers():
    log = [
        "[silencedetect @ 0x1] silence_start: 0",
        "[silencedetect @ 0x1] silence_end: 1.25 | silence_duration: 1.25",
        "[silencedetect @ 0x1] silence_start: 4.5",
        "[silencedetect @ 0x1] silence_end: 5 | silence_duration: 0.5",
        "[silencedetect @ 0x1] silence_start: 8.75",
    ]
    assert ae.silence_bounds(log, 10.0) == (1.25, 8.75)
    assert ae.silence_bounds(["silence_start: 0", "silence_end: 10"], 10.0) == (0.0, 10.0)
    assert ae.parse_replaygain(
        [
            "[Parsed_replaygain_0 @ 0x1] track_gain = +9.89 dB",
            "[Parsed_replaygain_0 @ 0x1] track_peak = 0.060887",
        ]
    ) == (9.89, 0.060887)
    cfg = ae.Export(fmt=ae.AudioFormat.FLAC, depth="s32:24", compression="8")
    assert ae.codec_args(cfg, 10) == [
        "-c:a",
        "flac",
        "-sample_fmt",
        "s32",
        "-bits_per_raw_sample",
        "24",
        "-compression_level",
        "8",
    ]
    assert ae.codec_args(ae.Export(fmt=ae.AudioFormat.MP3, size_bytes=1_000_000), 60) == [
        "-c:a",
        "libmp3lame",
        "-b:a",
        "129k",
    ]
    with pytest.raises(ValueError):
        ae.codec_args(ae.Export(fmt=ae.AudioFormat.MP3, size_bytes=1000), 600)
    chain = ae.base_chain(
        ae.Export(fmt=ae.AudioFormat.WAV, fade_in=1, fade_out=2), 10.0, (1.0, 9.0)
    )
    assert chain[-1] == "afade=t=out:st=6.000:d=2.000"


def test_midi_writer_and_transcriber(tmp_path):
    from core import midi

    path = str(tmp_path / "t.mid")
    midi.write_midi(path, [(60, 0.0, 0.5, 100), (64, 0.5, 1.0, 90)], program=40)
    data = open(path, "rb").read()
    assert (
        data[:4] == b"MThd"
        and data[14:18] == b"MTrk"
        and b"\xc0\x28" in data
        and data.endswith(b"\xff\x2f\x00")
    )
    levels = [[-100.0] * 40 for _ in range(midi.N_BINS)]
    for f in range(10, 30):
        levels[36][f] = -10.0  # C4 = bin 36
        levels[35][f] = levels[37][f] = -30.0  # leakage into the neighbours
    notes = midi.transcribe(levels, threshold=0.5, min_dur=0.05)
    assert [(n[0], round(n[1], 3)) for n in notes] == [(60, round(10 * midi.HOP / midi.RATE, 3))]


def test_waveform_region_filter():

    f = wf.region_filter([(1.0, 2.0, "mute", 0.0), (3.0, 4.0, "boost", 6.0)])
    assert f.startswith(
        "asetnsamples=n=256:p=0,volume='1+(0.000000-1)*clip(min(t-1.000,2.000-t)/0.02,0,1)'"
    )
    assert "1.995262" in f  # +6 dB
