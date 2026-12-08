"""Audio tools, part 1 - what 1.4.6 added: sped-up pauses (Silence Remover),
every track at once (Audio Extractor), the new sound as an extra track
(Audio Replacer), every track normalised (Loudness Normalizer), drift fixed (Audio Sync Shifter),
moments turned down (The Muter), rumble & hiss filter (Audio Dynamics),
music ducked under the voices (Audio Mixer), what's removed heard on its own
(Voice Isolation)."""

import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import audio_replace as ar
from core.ops import dynamics as dyn
from core.ops import extractor as xo
from core.ops import loudness as lo
from core.ops import mixer as mx
from core.ops import mute
from core.ops import silence as sil
from core.ops import sync as sy
from core.ops import voice_isolation as vi

# ── Silence Remover: the pauses sped up instead of cut ──────────────────────


def test_speed_segments_cover_the_whole_file():
    segs = sil.speed_segments([(0.0, 2.0), (5.0, 8.0)], 10.0, 4.0)
    assert segs == [(0.0, 2.0, 1.0), (2.0, 5.0, 4.0), (5.0, 8.0, 1.0), (8.0, 10.0, 4.0)]
    assert sil.output_length(segs) == pytest.approx(2 + 3 / 4 + 3 + 2 / 4)


def test_speed_segments_keep_a_tiny_pause_at_normal_speed():
    """A pause that would last under 0.1 s sped up is joined to its neighbours."""
    segs = sil.speed_segments([(0.0, 2.0), (2.2, 4.0)], 6.0, 8.0)
    assert segs == [(0.0, 4.0, 1.0), (4.0, 6.0, 8.0)]


def test_speed_graph_plays_pauses_faster_at_the_same_frame_rate():
    g = sil.speed_graph([(0.0, 2.0, 1.0), (2.0, 5.0, 4.0)], True, 30.0)
    assert "[vs1]trim=start=2.0000:end=5.0000,setpts=(PTS-STARTPTS)/4,fps=30[v1]" in g
    assert "[as1]atrim=start=2.0000:end=5.0000,asetpts=PTS-STARTPTS,atempo=4[a1]" in g
    assert "[vs0]trim=start=0.0000:end=2.0000,setpts=PTS-STARTPTS[v0]" in g
    assert g.endswith("concat=n=2:v=1:a=1[v][a]")
    assert "[v" not in sil.speed_graph([(0.0, 2.0, 1.0), (2.0, 5.0, 4.0)], False)


def test_pauses_graph_cuts_by_default():
    zones = [(0.0, 2.0), (5.0, 8.0)]
    graph, length = sil.pauses_graph(zones, 10.0, sil.Pauses.CUT, True, 30.0)
    assert graph == sil.cut_graph(zones, True, True) and length == pytest.approx(5.0)
    graph, length = sil.pauses_graph(zones, 10.0, sil.Pauses.X2, False)
    assert "atempo=2" in graph and length == pytest.approx(5.0 + 5.0 / 2)
    assert sil.Pauses.CUT.speed is None and sil.Pauses.X8.speed == 8.0


# ── Audio Extractor: every track, one file each ─────────────────────────────


def test_extractor_names_one_file_per_track():
    assert xo.extension("copy", False, "ac3") == ".ac3"
    assert xo.extension("copy", True, "ac3") == ".m4a"  # normalised: re-encoded
    assert xo.extension("flac", False, "aac") == ".flac"
    assert xo.track_paths("/x/film_audio.m4a", [".m4a", ".mp3"]) == [
        "/x/film_audio_track1.m4a",
        "/x/film_audio_track2.mp3",
    ]


# ── Audio Replacer: the new sound as an extra track ─────────────────────────


def test_added_track_keeps_what_the_container_can_hold():
    args = ar.added_track_args("mp4", ["aac", "pcm_s16le"])
    assert args[:2] == ["-c:a:0", "copy"]
    assert args[2:4] == ["-c:a:1", "aac"] and "-b:a:1" in args  # PCM can't go in MP4
    assert args[-4:] == ["-c:a:2", "aac", "-b:a:2", "192k"]
    assert ar.for_stream(["-c:a", "libopus", "-ar", "48000"], 3) == [
        "-c:a:3",
        "libopus",
        "-ar:a:3",
        "48000",
    ]


# ── Loudness Normalizer: every track ────────────────────────────────────────


def test_every_track_has_its_own_filter_and_keeps_its_tags():
    cmd = lo.all_tracks_cmd("in.mkv", ["volume=2", "volume=0.5"], "out.mkv", True)
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert graph == "[0:a:0]volume=2[a0];[0:a:1]volume=0.5[a1]"
    assert cmd[cmd.index("[a1]") + 1 : cmd.index("[a1]") + 3] == ["-map_metadata:s:a:1", "0:s:a:1"]
    assert "0:v?" in cmd and "0:s?" in cmd
    assert "0:v?" not in lo.all_tracks_cmd("in.mkv", ["anull"], "out.mka", True)
    assert lo.holds_several_tracks("x.mkv") and lo.holds_several_tracks("x.m4a")
    assert not lo.holds_several_tracks("x.wav") and not lo.holds_several_tracks("x.MP3")


# ── Audio Sync Shifter: drift ───────────────────────────────────────────────


def test_drift_tempo():
    assert sy.drift_tempo(600, 1.2) == pytest.approx(1.002)  # 1.2 s late by the end: faster
    assert sy.drift_tempo(600, -0.6) == pytest.approx(0.999)
    with pytest.raises(ValueError):
        sy.drift_tempo(10, -6)
    with pytest.raises(ValueError):
        sy.drift_tempo(0, 1)
    assert sy.reencode_filter(0.25, 1.002) == "adelay=delays=250:all=1,atempo=1.002000"
    assert sy.reencode_filter(-0.5) == "atrim=start=0.500,asetpts=PTS-STARTPTS"


# ── The Muter: turned down, not silenced ────────────────────────────────────


def test_mute_filter_turns_down_to_a_level():
    g = mute.gain_expr([(1.0, 2.0)], 0.05)
    assert mute.mute_filter([(1.0, 2.0)], 0.05, False, 0.2) == (
        f"aeval=val(ch)*(0.2000+0.8000*({g})):c=same"
    )
    assert mute.mute_filter([(1.0, 2.0)], 0.05, False) == f"aeval=val(ch)*({g}):c=same"


# ── Audio Dynamics: rumble & hiss filter ────────────────────────────────────


def test_cleanup_comes_first_and_leaves_the_top_alone_at_20k():
    d = dyn.Dynamics(cleanup=(80, 20000), limit=-1.0, sample_rate=48000)
    assert dyn.dynamics_filter(d).startswith("highpass=f=80:poles=2,alimiter=")
    d = dyn.Dynamics(cleanup=(100, 9000), sample_rate=48000)
    assert dyn.dynamics_filter(d) == "highpass=f=100:poles=2,lowpass=f=9000:poles=2"
    d = dyn.Dynamics(cleanup=(100, 18000), sample_rate=22050)  # nothing above 11 kHz
    assert dyn.dynamics_filter(d) == "highpass=f=100:poles=2"
    assert dyn.dynamics_filter(dyn.Dynamics()) == "anull"


# ── Audio Mixer: music ducked under the voices ──────────────────────────────


def test_mix_graph_ducks_the_beds_under_the_voices():
    music = mx.Track("m.mp3", 10.0, duck=True)
    voice = mx.Track("v.wav", 10.0)
    graph = mx.mix_graph([voice, music], mx.Master(video_volume=1.0, duck=True), 10.0)
    assert "[orig][t1]amix=inputs=2:duration=longest:normalize=0,asplit=2[voices][key]" in graph
    assert "[t2][key]sidechaincompress=threshold=0.05:ratio=8.0" in graph
    assert "[voices][ducked]amix=inputs=2" in graph
    # two beds are mixed first; one voice is split as it is
    graph = mx.mix_graph([voice, music, music], mx.Master(duck=True), 10.0)
    assert "[t1]asplit=2[voices][key]" in graph and "[t2][t3]amix=inputs=2" in graph
    assert "[bed][key]sidechaincompress" in graph


def test_mix_graph_without_voices_or_ducking_is_as_before():
    music = mx.Track("m.mp3", 10.0, duck=True)
    plain = mx.Track("m.mp3", 10.0)
    for master in (mx.Master(duck=True), mx.Master()):
        graph = mx.mix_graph([music, music], master, 10.0)
        assert "sidechaincompress" not in graph
        assert graph == mx.mix_graph([plain, plain], mx.Master(), 10.0)
    graph = mx.mix_graph([plain, music], mx.Master(duck=False), 10.0)
    assert "sidechaincompress" not in graph


# ── Voice Isolation: hear what's removed ────────────────────────────────────


def test_denoise_filter_can_give_what_it_removes():
    neural = vi.denoise_filter("neural", model="/m/sh.rnnn", blend=0.25, removed=True)
    assert neural.startswith("arnndn=") and neural.endswith(":mix=-0.75")  # no high-pass
    assert vi.denoise_filter("fft", floor_db=-40, reduction_db=20, removed=True) == (
        "afftdn=nf=-40:nr=20:tn=1:om=n"
    )
    assert vi.denoise_filter("nlm", rumble=False, removed=True) == "anlmdn=s=0.00015:o=n"
    assert vi.denoise_filter("fft", rumble=False) == "afftdn=nf=-30:nr=12:tn=1"


# ── The pages ────────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def talk(media, tmp_path_factory):
    """6 s of picture with sound, silent from 2 s to 4 s."""
    out = str(tmp_path_factory.mktemp("talk") / "talk.mp4")
    cmd = [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30"]
    cmd += ["-i", media["wav_silence"], "-t", "6", "-c:v", "libx264", "-pix_fmt", "yuv420p"]
    subprocess.run([*cmd, "-c:a", "aac", "-shortest", out], check=True, capture_output=True)
    return out


@pytest.fixture(scope="module")
def two_tracks(media, tmp_path_factory):
    """A video with two sound tracks: AAC (440 Hz) and MP3 (the music bed)."""
    out = str(tmp_path_factory.mktemp("tracks") / "two_tracks.mkv")
    cmd = [ff.ffmpeg_path(), "-y", "-i", media["h264"], "-i", media["mp3"]]
    cmd += ["-map", "0:v", "-map", "0:a", "-map", "1:a", "-c", "copy", "-t", "6", out]
    subprocess.run(cmd, check=True, capture_output=True)
    return out


def _beeps(path):
    """When each beep in *path*'s sound starts (s)."""
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-i", path, "-vn"]
    cmd += ["-af", "silencedetect=noise=-30dB:d=0.3", "-f", "null", "-"]
    log = subprocess.run(cmd, check=True, capture_output=True, text=True).stderr
    return [end for _start, end in sil.parse_silences(log, 99.0)][:-1]


def _mean_volume(path, start, seconds):
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-ss", str(start), "-t", str(seconds), "-i", path]
    cmd += ["-vn", "-af", "volumedetect", "-f", "null", "-"]
    log = subprocess.run(cmd, check=True, capture_output=True, text=True).stderr
    return float(log.split("mean_volume:")[1].split("dB")[0])


def _band_volume(path, hz, start, seconds):
    """Mean level (dB) of *path*'s sound around *hz* between *start* and +*seconds*."""
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-ss", str(start), "-t", str(seconds), "-i", path]
    cmd += ["-af", f"bandpass=f={hz}:width_type=q:w=8,volumedetect", "-f", "null", "-"]
    log = subprocess.run(cmd, check=True, capture_output=True, text=True).stderr
    return float(log.split("mean_volume:")[1].split("dB")[0])
