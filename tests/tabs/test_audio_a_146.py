"""Audio tools, part 1 - what 1.4.6 added: sped-up pauses (Silence Remover),
every track at once (Audio Extractor), the new sound as an extra track
(Audio Replacer), every track normalised (Loudness Normalizer), drift fixed (Audio Sync Shifter),
moments turned down (The Muter), rumble & hiss filter (Audio Dynamics),
music ducked under the voices (Audio Mixer), what's removed heard on its own
(Voice Isolation)."""

import subprocess

import pytest

from core import ffmpeg as ff
from core import loudness as ln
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
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


def _ok(ui):
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert not ui.dialogs.warnings(), ui.dialogs.warnings()


def _src(ui, tab, path):
    tab.src_var.set(path)
    ui.pump(0.6)


@pytest.fixture(scope="module")
def talk(media, tmp_path_factory):
    """6 s of picture with sound, silent from 2 s to 4 s."""
    out = str(tmp_path_factory.mktemp("talk") / "talk.mp4")
    cmd = [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30"]
    cmd += ["-i", media["wav_silence"], "-t", "6", "-c:v", "libx264", "-pix_fmt", "yuv420p"]
    subprocess.run([*cmd, "-c:a", "aac", "-shortest", out], check=True, capture_output=True)
    return out


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_silence_remover_speeds_up_the_pauses(ui, talk, outdir):
    """Sped up 4x, the pause stays in, a quarter as long: picture and sound
    keep the same length and the frame rate stays 30."""
    ui.reset()
    tab = ui.open("Silence Remover")
    _src(ui, tab, talk)
    tab.pauses.value = sil.Pauses.X4
    out = str(outdir / "sped.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(120)
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    # kept: 0-2.15 and 3.85-6 (0.15 s around speech); the 1.7 s between, 4x faster
    assert info.duration == pytest.approx(2.15 + 2.15 + 1.7 / 4, abs=0.12)
    assert info.require_video().fps == pytest.approx(30, abs=0.5)
    assert info.require_audio().duration == pytest.approx(info.require_video().duration, abs=0.1)


@pytest.fixture(scope="module")
def two_tracks(media, tmp_path_factory):
    """A video with two sound tracks: AAC (440 Hz) and MP3 (the music bed)."""
    out = str(tmp_path_factory.mktemp("tracks") / "two_tracks.mkv")
    cmd = [ff.ffmpeg_path(), "-y", "-i", media["h264"], "-i", media["mp3"]]
    cmd += ["-map", "0:v", "-map", "0:a", "-map", "1:a", "-c", "copy", "-t", "6", out]
    subprocess.run(cmd, check=True, capture_output=True)
    return out


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("fmt", ["copy", "flac"])
def test_extractor_every_track(ui, two_tracks, outdir, fmt):
    """ "Every track" writes one file per track, named after the output."""
    from core import i18n

    ui.reset()
    tab = ui.fresh("Audio Extractor")  # nothing left set by earlier tests
    _src(ui, tab, two_tracks)
    every = i18n.t("extractor.every_track")
    assert every in tab.track_box.cget("values")
    tab.fmt_var.set(xo.FORMATS[fmt].label)
    tab.track_var.set(every)
    tab.out_row.set(str(outdir / "both.m4a"))
    tab._render()
    ui.wait_idle(120)
    _ok(ui)
    want = {"copy": [("both_track1.m4a", "aac"), ("both_track2.mp3", "mp3")]}.get(
        fmt, [("both_track1.flac", "flac"), ("both_track2.flac", "flac")]
    )
    for name, codec in want:
        info = ff.probe(str(outdir / name), use_cache=False)
        assert info.require_audio().codec == codec and not info.has_video
        assert info.duration == pytest.approx(6, abs=0.2)
    assert sorted(p.name for p in outdir.iterdir()) == [n for n, _c in want]


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_extractor_offers_every_track_only_with_several(ui, media):
    from core import i18n

    ui.reset()
    tab = ui.open("Audio Extractor")
    _src(ui, tab, media["h264"])
    assert i18n.t("extractor.every_track") not in tab.track_box.cget("values")


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_replacer_adds_an_extra_track(ui, media, outdir):
    """The original sound stays (copied, first); the new one follows it."""
    from tabs.audio import replacer

    ui.reset()
    tab = ui.open("Audio Replacer")
    _src(ui, tab, media["h264"])
    tab.audio_row.set(media["mp3"])
    tab.mode_var.set(replacer.modes()["add"])
    out = str(outdir / "two_tracks.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(120)
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    first, second = info.audio_streams
    original = ff.probe(media["h264"]).require_audio()
    assert first.codec == original.codec and first.channels == original.channels
    assert second.codec == "aac" and second.channels == 2
    assert second.duration == pytest.approx(info.require_video().duration, abs=0.15)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_loudness_every_track(ui, two_tracks, outdir):
    """Both tracks measured and normalised on their own; the picture kept."""
    from core import i18n

    ui.reset()
    tab = ui.open("Loudness Normalizer")
    _src(ui, tab, two_tracks)
    tab.track_var.set(i18n.t("loudness.every_track"))
    tab._analyse()
    ui.wait_idle(120)
    assert tab.report.cget("text").count("LUFS") == 2
    out = str(outdir / "both_loud.mkv")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(180)
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    assert info.has_video and len(info.audio_streams) == 2
    for n in range(2):
        assert ln.measure(out, -16, -1.5, 11, stream=n).input_i == pytest.approx(-16, abs=1.0)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_loudness_every_track_needs_a_file_that_holds_them(ui, two_tracks, outdir):
    from core import i18n

    ui.reset()
    tab = ui.open("Loudness Normalizer")
    _src(ui, tab, two_tracks)
    tab.track_var.set(i18n.t("loudness.every_track"))
    tab.out_row.set(str(outdir / "both.wav"))
    tab._render()
    ui.wait_idle(30)
    assert ui.dialogs.warnings()
    assert not list(outdir.iterdir())


def _beeps(path):
    """When each beep in *path*'s sound starts (s)."""
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-i", path, "-vn"]
    cmd += ["-af", "silencedetect=noise=-30dB:d=0.3", "-f", "null", "-"]
    log = subprocess.run(cmd, check=True, capture_output=True, text=True).stderr
    return [end for _start, end in sil.parse_silences(log, 99.0)][:-1]


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_sync_fixes_a_drift(ui, outdir, tmp_path):
    """Beeps due at 1, 5 and 9 s, recorded 1% slow (so 0.1 s late by the end
    of 10 s): with a drift of 0.1 s they land back 4 s apart."""
    src = str(tmp_path / "drifting.mp4")
    beeps = "aevalsrc='0.5*sin(2*PI*1000*t)*between(mod(t\\,4)\\,1\\,1.15)':s=48000:d=10.2"
    cmd = [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:d=10"]
    cmd += ["-f", "lavfi", "-i", f"{beeps},atempo=0.990099", "-t", "10"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", src]
    subprocess.run(cmd, check=True, capture_output=True)
    before = _beeps(src)  # (each found a little early: the encoder's start-up)
    assert before[2] - before[0] == pytest.approx(8.08, abs=0.01)
    ui.reset()
    tab = ui.open("Audio Sync Shifter")
    _src(ui, tab, src)
    tab.drift_var.set("0.1")
    out = str(outdir / "in_sync.mp4")
    tab.out_row.set(out)
    try:
        tab._render()
        ui.wait_idle(120)
    finally:
        tab.drift_var.set("0")  # the page is shared with later tests
    _ok(ui)
    after = _beeps(out)
    assert after[2] - after[0] == pytest.approx(8.0, abs=0.01)
    assert after[1] - after[0] == pytest.approx(4.0, abs=0.01)
    assert after[0] == pytest.approx(before[0] - 0.01, abs=0.02)
    assert ff.probe(out, use_cache=False).duration == pytest.approx(10, abs=0.1)


def _mean_volume(path, start, seconds):
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-ss", str(start), "-t", str(seconds), "-i", path]
    cmd += ["-vn", "-af", "volumedetect", "-f", "null", "-"]
    log = subprocess.run(cmd, check=True, capture_output=True, text=True).stderr
    return float(log.split("mean_volume:")[1].split("dB")[0])


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_muter_turns_a_moment_down(ui, media, outdir):
    """Turned down to 20%: about 14 dB quieter inside the moment, unchanged outside."""
    ui.reset()
    tab = ui.open("The Muter")
    _src(ui, tab, media["h264"])
    tab.ranges.clear()
    tab.add_range(1.0, 3.0)
    tab.mode_var.set("lower")
    tab.level_var.set("20")
    out = str(outdir / "lowered.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(120)
    _ok(ui)
    inside, outside = _mean_volume(out, 1.5, 1.0), _mean_volume(out, 4.0, 1.0)
    assert inside - outside == pytest.approx(-14.0, abs=1.0)
    assert outside == pytest.approx(_mean_volume(media["h264"], 4.0, 1.0), abs=0.5)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_dynamics_cuts_rumble(ui, outdir, tmp_path):
    """A 50 Hz hum through the chain, then with the high-pass at 200 Hz switched
    on: two octaves below it, the hum is far quieter."""
    hum = str(tmp_path / "hum.wav")
    cmd = [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "sine=frequency=50:duration=4"]
    subprocess.run([*cmd, hum], check=True, capture_output=True)
    ui.reset()
    tab = ui.open("Audio Dynamics")
    tab.src_var.set(hum)
    assert not tab.switches["cleanup_on"].get()  # off unless asked for
    tab.switches["gate_on"].set(False)  # (it would silence the quieter hum by itself)
    levels = []
    for on in (False, True):
        tab.switches["cleanup_on"].set(on)
        tab.controls["highpass"].set(200)
        out = str(outdir / f"hum_{on}.wav")
        tab.out_var.set(out)
        tab._render()
        ui.wait_idle(120)
        _ok(ui)
        levels.append(_mean_volume(out, 1.0, 2.0))
    assert levels[1] < levels[0] - 18  # 12 dB an octave


def _band_volume(path, hz, start, seconds):
    """Mean level (dB) of *path*'s sound around *hz* between *start* and +*seconds*."""
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-ss", str(start), "-t", str(seconds), "-i", path]
    cmd += ["-af", f"bandpass=f={hz}:width_type=q:w=8,volumedetect", "-f", "null", "-"]
    log = subprocess.run(cmd, check=True, capture_output=True, text=True).stderr
    return float(log.split("mean_volume:")[1].split("dB")[0])


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_mixer_ducks_the_music_under_the_voice(ui, media, talk, outdir):
    """The video's own sound speaks at 0-2 s and 4-6 s; the music (220 Hz and
    330 Hz) dips there when ducked, and only when ducked."""
    from tabs.audio import mixer

    ui.reset()
    tab = ui.open("Audio Mixer")
    tab.vid_var.set(talk)
    tab.keep_vid_audio_var.set(True)
    tab.vid_audio_vol_var.set(2.0)  # a voice at a usual level (the tone is quiet)
    tab.normalize_var.set(False)
    music = tab.tracks[0]
    music.path_var.set(media["mp3"])
    music.type_var.set(mixer.TRACK_TYPES[1])  # background music
    for extra in tab.tracks[1:]:
        extra.enabled.set(False)
    tab.out_fmt.value = mixer.MixOutput.WAV
    dips = []
    for duck in (False, True):
        tab.duck_var.set(duck)
        out = str(outdir / f"mix_{duck}.wav")
        tab.out_var.set(out)
        tab._render()
        ui.wait_idle(120)
        _ok(ui)
        speaking, quiet = _band_volume(out, 220, 0.7, 1.0), _band_volume(out, 220, 2.6, 1.0)
        dips.append(speaking - quiet)
    assert dips[0] == pytest.approx(0, abs=1.0)
    assert dips[1] < -6


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_voice_isolation_lets_you_hear_what_is_removed(ui, outdir, tmp_path, monkeypatch):
    """The button previews the noise alone: run through FFmpeg, a tone in hiss
    comes out as hiss with the tone left out."""
    from tabs import common

    noisy = str(tmp_path / "noisy.wav")
    cmd = [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=4"]
    cmd += ["-f", "lavfi", "-i", "anoisesrc=d=4:c=white:a=0.02:r=44100"]
    cmd += ["-filter_complex", "[0][1]amix=inputs=2:normalize=0", noisy]
    subprocess.run(cmd, check=True, capture_output=True)
    heard = []
    monkeypatch.setattr(common, "preview_audio", lambda _tab, src, af: heard.append((src, af)))
    ui.reset()
    tab = ui.open("Voice Isolation")
    _src(ui, tab, noisy)
    tab.method_var.set("fft")
    tab._preview_removed()
    _ok(ui)
    ((src, af),) = heard
    assert src == noisy and af.endswith(":om=n") and "highpass" not in af
    removed = str(outdir / "removed.wav")
    run = [ff.ffmpeg_path(), "-y", "-i", noisy, "-af", af, removed]
    subprocess.run(run, check=True, capture_output=True)
    tone_in, tone_out = _band_volume(noisy, 440, 1, 2), _band_volume(removed, 440, 1, 2)
    assert tone_out < tone_in - 15  # the tone (the "voice") stays out of it...
    assert _mean_volume(removed, 1, 2) > -60  # ...the hiss is there
