"""A film's sound when a tool re-encodes it: 5.1 / 7.1 kept or mixed down to
stereo (dialogue kept clear, or Pro Logic II), fitted into codecs that hold
fewer channels, Opus given a layout it takes, and AC-3 / E-AC-3 / DTS / TrueHD
passed through untouched where the container holds them."""

from __future__ import annotations

import re
import subprocess

import pytest

from core import audio_keep as ak
from core import ffmpeg as ff
from core.audio_keep import Surround
from core.ops import codec as co

FIVE_ONE = ff.Stream(index=1, type="audio", codec="ac3", channels=6, channel_layout="5.1(side)")


def _audio(codec: str, channels: int = 6, layout: str = "5.1(side)") -> ff.Stream:
    return ff.Stream(index=1, type="audio", codec=codec, channels=channels, channel_layout=layout)


# ── the decisions ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("container", "codec", "held"),
    [
        ("mkv", "dts", True),
        ("mkv", "truehd", True),
        ("mp4", "ac3", True),
        ("mp4", "eac3", True),
        ("mp4", "dts", False),
        ("mp4", "truehd", False),
        ("mov", "eac3", True),
        ("m4v", "eac3", False),
        ("ts", "truehd", True),
        ("webm", "ac3", False),
        ("mkv", "aac", False),  # not a passthrough format
    ],
)
def test_which_containers_hold_which_formats(container, codec, held):
    assert ak.can_pass(container, codec) is held


def test_passthrough_copies_when_the_container_holds_it():
    p = ak.plan(_audio("dts"), "aac", "mkv", passthrough=True)
    assert p.copied and "DTS" in p.notes[0]


def test_passthrough_falls_back_to_the_chosen_codec():
    p = ak.plan(_audio("dts"), "aac", "mp4", passthrough=True)
    assert (p.codec, p.filters) == ("aac", "")  # AAC holds 5.1 as it is
    assert "DTS" in p.notes[0]
    p = ak.plan(_audio("truehd"), "copy", "mp4", passthrough=True)
    assert p.codec == "aac" and len(p.notes) == 1
    p = ak.plan(_audio("ac3"), "aac", "webm", passthrough=True)
    assert (p.codec, p.filters) == ("opus", ak.OPUS_LAYOUTS)


def test_without_passthrough_the_chosen_codec_is_used():
    assert ak.plan(_audio("ac3"), "aac", "mkv").codec == "aac"


def test_copy_now_copies_dts_and_truehd_into_mkv():
    assert ak.plan(_audio("dts"), "copy", "mkv").copied
    assert ak.plan(_audio("truehd"), "copy", "ts").copied
    assert ak.plan(_audio("eac3"), "copy", "mov").copied


@pytest.mark.parametrize(
    ("surround", "filters"),
    [(Surround.STEREO, ak.DIALOGUE_DOWNMIX), (Surround.PROLOGIC, ak.PROLOGIC_DOWNMIX)],
)
def test_mixing_down_wins_over_passthrough_and_copy(surround, filters):
    p = ak.plan(FIVE_ONE, "copy", "mkv", surround=surround, passthrough=True)
    assert (p.codec, p.filters) == ("opus", filters)  # MKV's usual codec
    p = ak.plan(FIVE_ONE, "aac", "mp4", surround=surround)
    assert (p.codec, p.filters) == ("aac", filters)
    assert "5.1" in p.notes[-1]


def test_stereo_sources_are_left_alone():
    stereo = _audio("aac", 2, "stereo")
    assert ak.plan(stereo, "mp3", "mkv", surround=Surround.STEREO) == ak.TrackPlan("mp3")
    assert ak.plan(stereo, "opus", "mkv") == ak.TrackPlan("opus")


@pytest.mark.parametrize(
    ("source", "want", "filters"),
    [
        (FIVE_ONE, "mp3", ak.DIALOGUE_DOWNMIX),  # MP3: two channels at most
        (_audio("truehd", 8, "7.1"), "ac3", "aresample=ochl=5.1(side)"),  # AC-3: 5.1 at most
        (_audio("truehd", 8, "7.1"), "aac", ""),  # AAC holds 7.1
        (FIVE_ONE, "flac", ""),
        (FIVE_ONE, "opus", ak.OPUS_LAYOUTS),  # Opus: relabelled, not refused
    ],
)
def test_kept_surround_is_fitted_into_the_codec(source, want, filters):
    p = ak.plan(source, want, "mkv")
    assert (p.codec, p.filters) == (want, filters)
    assert bool(p.notes) is (filters not in ("", ak.OPUS_LAYOUTS))


def test_a_codec_the_container_cant_hold_is_swapped():
    p = ak.plan(FIVE_ONE, "aac", "webm")
    assert p.codec == "opus" and p.notes


def test_track_args():
    assert ak.track_args(ak.TrackPlan("copy"), 1, "mkv") == ["-c:a:1", "copy"]
    args = ak.track_args(ak.TrackPlan("aac", ak.DIALOGUE_DOWNMIX), 2, "mp4", "256k")
    assert args[:4] == ["-c:a:2", "aac", "-b:a:2", "256k"]
    assert args[-2:] == ["-filter:a:2", ak.DIALOGUE_DOWNMIX]


# ── Opus, for every command ───────────────────────────────────────────────────


def _cmd(*middle: str) -> list[str]:
    return ["ffmpeg", "-i", "in.mkv", *middle, "out.webm"]


@pytest.mark.parametrize(
    ("middle", "expected"),
    [
        (("-c:a", "libopus"), ("-c:a", "libopus", "-af", ak.OPUS_LAYOUTS)),
        (("-c:a:1", "libopus"), ("-c:a:1", "libopus", "-filter:a:1", ak.OPUS_LAYOUTS)),
        (
            ("-af", "volume=2", "-c:a", "libopus"),
            ("-af", f"volume=2,{ak.OPUS_LAYOUTS}", "-c:a", "libopus"),
        ),
    ],
)
def test_opus_is_given_a_layout_it_takes(middle, expected):
    assert ak.opus_layouts(_cmd(*middle)) == _cmd(*expected)


@pytest.mark.parametrize(
    "middle",
    [
        ("-c:a", "aac"),
        ("-c:a", "libopus", "-filter_complex", "[0:a]volume=2[a]"),  # a graph: can't tell
        ("-c:a:0", "libopus", "-c:a:1", "libopus"),  # several
        ("-af", "x", "-filter:a:1", "y", "-c:a", "libopus"),
        ("-c:a", "libopus", "-af", ak.DIALOGUE_DOWNMIX + "," + ak.OPUS_LAYOUTS),  # already set
    ],
)
def test_opus_commands_it_cant_be_sure_of_are_left_alone(middle):
    assert ak.opus_layouts(_cmd(*middle)) == _cmd(*middle)


# ── real sound ────────────────────────────────────────────────────────────────

TONE = "0.5*sin(2*PI*440*t)"


def _surround(path: str, *channels: str, layout: str = "5.1(side)", codec: str = "pcm_s16le"):
    """A second of 5.1 sound with *channels* (one expression each) - in a WAV, or
    encoded with *codec* (with a small picture, in an MKV)."""
    src = ["-f", "lavfi", "-i", f"aevalsrc={'|'.join(channels)}:c={layout}:s=48000:d=1"]
    if path.endswith(".mkv"):
        picture = ["-f", "lavfi", "-i", "testsrc2=s=160x90:r=10:d=1"]
        src = [*picture, *src, "-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8"]
    subprocess.run(
        [
            ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", *src, "-t", "1",
            "-c:a", codec, "-strict", "-2", path,
        ],
        check=True,
    )  # fmt: skip
    return path


def _only(at: int, n: int = 6) -> list[str]:
    """The tone in channel *at* of *n*, silence in the others."""
    return [TONE if i == at else "0" for i in range(n)]


def _mean_db(path: str, mix: str = "c0") -> float:
    """The mean level of *mix* of the output's channels (c0: left, c0-c1: the difference)."""
    r = subprocess.run(
        [
            ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-i", path,
            "-af", f"pan=mono|c0={mix},volumedetect", "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )  # fmt: skip
    found = re.search(r"mean_volume: (-?[\d.]+|-inf) dB", r.stderr)
    assert found, r.stderr[-500:]
    return float(found.group(1)) if found.group(1) != "-inf" else -200.0


def _render(src: str, out: str, p: ak.TrackPlan, container: str) -> ff.MediaInfo:
    cmd = [ff.ffmpeg_path(), "-y", "-i", src, "-map", "0:a:0"]
    res = ff.run([*cmd, *ak.track_args(p, 0, container), out])
    assert res.ok, res.error_summary
    return ff.probe(out, use_cache=False)


def _levels(tmp_path, how: Surround | None) -> dict[str, float]:
    """The left output's level for a tone in the centre, the front left and the
    surround left alone, mixed down *how* (None: FFmpeg's plain -ac 2)."""
    found: dict[str, float] = {}
    for name, at in (("centre", 2), ("front", 0), ("surround", 4)):
        src = _surround(str(tmp_path / f"{name}.wav"), *_only(at))
        out = str(tmp_path / f"{name}_{how or 'plain'}.wav")
        if how is None:
            res = ff.run([ff.ffmpeg_path(), "-y", "-i", src, "-ac", "2", out])
            assert res.ok, res.error_summary
        else:
            _render(src, out, ak.plan(_audio("pcm_s16le"), "pcm16", "wav", surround=how), "wav")
        found[name] = _mean_db(out)
    return found


def test_the_stereo_mix_keeps_dialogue_clear(tmp_path):
    """The centre channel (the voices) comes out 3 dB over the fronts and 6 dB over the
    surrounds - FFmpeg's plain -ac 2 puts it 3 dB *under* the fronts."""
    mine = _levels(tmp_path, Surround.STEREO)
    plain = _levels(tmp_path, None)
    assert mine["centre"] - mine["front"] == pytest.approx(3.0, abs=0.5)
    assert mine["centre"] - mine["surround"] == pytest.approx(6.0, abs=0.5)
    assert plain["centre"] - plain["front"] == pytest.approx(-3.0, abs=0.5)
    assert mine["centre"] > plain["centre"]  # louder voices, not just quieter effects


def test_the_pro_logic_mix_puts_the_surrounds_out_of_phase(tmp_path):
    """A surround channel goes into both sides in opposite phase (a Pro Logic II decoder
    steers it back to the rear); the centre goes into both in phase."""
    p = ak.plan(_audio("pcm_s16le"), "pcm16", "wav", surround=Surround.PROLOGIC)
    rear = _surround(str(tmp_path / "rear.wav"), *_only(4))
    info = _render(rear, str(tmp_path / "rear_pl2.wav"), p, "wav")
    assert info.require_audio().channels == 2
    out = str(tmp_path / "rear_pl2.wav")
    assert _mean_db(out, "c0-c1") - _mean_db(out, "c0+c1") > 6
    centre = _surround(str(tmp_path / "centre.wav"), *_only(2))
    out = str(tmp_path / "centre_pl2.wav")
    _render(centre, out, p, "wav")
    assert _mean_db(out, "c0+c1") - _mean_db(out, "c0-c1") > 40


def test_mp3_of_surround_sound_is_stereo_with_clear_dialogue(tmp_path):
    src = _surround(str(tmp_path / "centre.wav"), *_only(2))
    p = ak.plan(_audio("pcm_s16le"), "mp3", "mp3")
    assert p.filters == ak.DIALOGUE_DOWNMIX
    info = _render(src, str(tmp_path / "out.mp3"), p, "mp3")
    assert info.require_audio().channels == 2


@pytest.mark.parametrize(("layout", "n"), [("5.1(side)", 6), ("7.1", 8)])
def test_opus_takes_a_films_surround_sound(tmp_path, layout, n):
    """libopus refuses 5.1(side): kept surround is relabelled for it - in the plan, and
    in any command the app runs (core.ffmpeg.adjust_command)."""
    src = _surround(str(tmp_path / "film.wav"), *([TONE] * n), layout=layout)
    info = _render(
        src, str(tmp_path / "planned.mka"), ak.plan(_audio("ac3", n, layout), "opus", "mkv"), "mkv"
    )
    assert info.require_audio().channels == n
    out = str(tmp_path / "bare.webm")
    res = ff.run([ff.ffmpeg_path(), "-y", "-i", src, "-c:a", "libopus", "-b:a", "256k", out])
    assert res.ok, res.error_summary
    assert ff.probe(out, use_cache=False).require_audio().channels == n


# ── passthrough in the Codec Cruncher ─────────────────────────────────────────


@pytest.fixture(scope="module")
def films(tmp_path_factory) -> dict[str, str]:
    """A tiny film with 5.1 sound in each passthrough format."""
    folder = tmp_path_factory.mktemp("films")
    codecs = {"ac3": "ac3", "eac3": "eac3", "dts": "dca", "truehd": "truehd"}
    return {
        name: _surround(str(folder / f"{name}.mkv"), *([TONE] * 6), codec=encoder)
        for name, encoder in codecs.items()
    }


@pytest.mark.parametrize(
    ("container", "copied"),
    [
        ("mkv", {"ac3", "eac3", "dts", "truehd"}),
        ("mp4", {"ac3", "eac3"}),
        ("webm", set()),
    ],
)
def test_codec_cruncher_passes_surround_formats_through(films, tmp_path, container, copied):
    """Each format copied untouched where the container holds it, otherwise encoded with
    the chosen codec (AAC; WebM's Opus) - 5.1 kept either way."""
    for name, src in films.items():
        info = ff.probe(src)
        out = str(tmp_path / f"{name}.{container}")
        cmd, notes = co.crunch_cmd(src, out, info, None, co.Sound(passthrough=True), container)
        res = ff.run(cmd)
        assert res.ok, (name, container, res.error_summary)
        sound = ff.probe(out, use_cache=False).require_audio()
        expected = name if name in copied else ("opus" if container == "webm" else "aac")
        assert (sound.codec, sound.channels) == (expected, 6), (name, container)
        assert notes


def test_codec_cruncher_mixes_down_when_asked(films, tmp_path):
    src = films["dts"]
    out = str(tmp_path / "stereo.mkv")
    sound = co.Sound(surround=Surround.STEREO, passthrough=True)
    cmd, _notes = co.crunch_cmd(src, out, ff.probe(src), None, sound, "mkv")
    assert ff.run(cmd).ok
    sound = ff.probe(out, use_cache=False).require_audio()
    assert (sound.codec, sound.channels) == ("aac", 2)


# ── the Format Converter and the Audio Converter ──────────────────────────────


def test_format_converter_keeps_dts_in_mkv_and_converts_it_for_mp4(films, tmp_path):
    from core.ops.converter import convert_cmd, stream_args

    info = ff.probe(films["dts"])
    _pre, args, _notes, summary = stream_args(info, "mkv", smart=True)
    assert "audio dts copied" in summary  # it used to be re-encoded
    for fmt, smart, codec in (("mp4", True, "aac"), ("mkv", False, "opus")):
        pre, args, _notes, _summary = stream_args(info, fmt, smart)
        out = str(tmp_path / f"film.{fmt}")
        res = ff.run(convert_cmd(films["dts"], out, pre, args))
        assert res.ok, res.error_summary  # Opus of 5.1(side) used to fail
        assert ff.probe(out, use_cache=False).require_audio().channels == 6
        assert ff.probe(out, use_cache=False).require_audio().codec == codec


def test_format_converter_sound_choices(films):
    from core.ops.converter import stream_args

    info = ff.probe(films["truehd"])
    stereo = ak.SoundChoice(Surround.STEREO)
    _pre, args, notes, _s = stream_args(info, "mkv", smart=False, sound=stereo)
    assert args[args.index("-filter:a:0") + 1] == ak.DIALOGUE_DOWNMIX and notes
    _pre, args, _notes, summary = stream_args(
        info, "mp4", smart=False, sound=ak.SoundChoice(passthrough=True)
    )
    assert "-filter:a:0" not in args and "audio truehd → aac" in summary  # MP4: no TrueHD
    _pre, args, _notes, summary = stream_args(
        ff.probe(films["eac3"]), "mp4", smart=False, sound=ak.SoundChoice(passthrough=True)
    )
    assert "audio eac3 copied" in summary
    _pre, args, _notes, _s = stream_args(info, "mp3", smart=True)
    assert args[args.index("-af") + 1] == ak.DIALOGUE_DOWNMIX  # MP3 holds stereo


@pytest.mark.parametrize(
    ("channels", "first", "ac"),
    [
        ("2", ak.DIALOGUE_DOWNMIX, None),
        ("dpl2", ak.PROLOGIC_DOWNMIX, None),
        ("6", None, "6"),
        ("", None, None),
    ],
)
def test_audio_converter_mixes_stereo_with_a_filter(channels, first, ac):
    from core.ops import audio_export as ae

    e = ae.Export(fmt=ae.AudioFormat.MP3, channels=channels, volume=3)
    chain = ae.base_chain(e, 10.0)
    assert chain[0] == (first or "volume=3dB")  # first: loudness is measured after it
    options = ae._output_options(e, chain, "out.mp3")
    assert (options[options.index("-ac") + 1] if "-ac" in options else None) == ac


def test_audio_extractor_mixes_surround(films, tmp_path):
    """MP3 holds stereo (the clear-dialogue mix); Opus keeps 5.1(side); a stereo mix
    is measured for loudness after the mix-down."""
    from core.ops import extractor as xo

    sound = ff.probe(films["ac3"]).require_audio()
    assert xo.sound_filter(sound, "mp3", Surround.KEEP) == ak.DIALOGUE_DOWNMIX
    assert xo.sound_filter(sound, "opus", Surround.KEEP) == ak.OPUS_LAYOUTS
    assert xo.sound_filter(sound, "aac", Surround.PROLOGIC) == ak.PROLOGIC_DOWNMIX
    assert xo.sound_filter(sound, "copy", Surround.STEREO) == ""
    job = xo.ExtractJob(
        src=films["ac3"], stream=0, start=0.0, end=None, encode=xo.FORMATS["opus"].args,
        normalise=False, sample_rate=48000, seconds=1.0, mix=ak.OPUS_LAYOUTS,
    )  # fmt: skip
    out = str(tmp_path / "film.opus")
    res = ff.run(job.command(out))
    assert res.ok, res.error_summary
    assert ff.probe(out, use_cache=False).require_audio().channels == 6


def test_loudness_is_measured_after_the_mix_down():
    from core import loudness as ln

    cmd = ln.measure_cmd("in.mkv", -16, -1.5, 11, before=ak.DIALOGUE_DOWNMIX)
    assert cmd[cmd.index("-af") + 1].startswith(ak.DIALOGUE_DOWNMIX + ",loudnorm=")


def test_the_command_line_mixes_down_and_passes_through(films, tmp_path):
    from core import cli

    out = tmp_path / "stereo.mp4"
    assert (
        cli.main(["convert", films["dts"], "--to", "mp4", "--surround", "stereo", "-o", str(out)])
        == 0
    )
    sound = ff.probe(str(out), use_cache=False).require_audio()
    assert (sound.codec, sound.channels) == ("aac", 2)
    out = tmp_path / "passed.mkv"
    args = ["convert", films["truehd"], "--to", "mkv", "--reencode", "--passthrough"]
    assert cli.main([*args, "-o", str(out)]) == 0
    assert ff.probe(str(out), use_cache=False).require_audio().codec == "truehd"


def test_an_opus_film_is_still_copied_to_opus(tmp_path):
    from core.ops.converter import stream_args

    src = _surround(str(tmp_path / "film.mkv"), *([TONE] * 6), layout="5.1", codec="libopus")
    _pre, args, _notes, summary = stream_args(ff.probe(src), "opus", smart=True)
    assert "copied" in summary and "-af" not in args
