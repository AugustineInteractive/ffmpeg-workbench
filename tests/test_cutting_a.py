"""1.4.6 additions to the cutting room (group a): the command builders, checked
on their own and by rendering with the real FFmpeg."""

from __future__ import annotations

import pytest

from core import concat
from core import encoders as enc
from core import ffmpeg as ff
from core.ops import beat_montage as bm
from core.ops import crossfader as xf
from core.ops import rotate_flip, splicer, trim
from core.ops import side_by_side as sbs
from core.ops import splitter as sp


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


# ── Quick Trimmer: keyframes ─────────────────────────────────────────────────


def test_trimmer_reads_keyframes_from_packet_flags():
    text = "0.000000,K__\n0.100000,___\n0.033333,___\n1.000000,K_\nN/A,K__\n1.000000,K__\n"
    assert trim.parse_keyframes(text) == [0.0, 1.0]
    assert trim.parse_keyframes("") == []


@pytest.mark.parametrize(
    ("at", "want"), [(0.0, 0.0), (1.4, 1.0), (1.6, 2.0), (9.0, 3.0), (-1.0, 0.0)]
)
def test_trimmer_nearest_keyframe(at, want):
    assert trim.nearest_keyframe([0.0, 1.0, 2.0, 3.0], at) == want


def test_trimmer_nearest_keyframe_of_none():
    assert trim.nearest_keyframe([], 2.0) is None


@pytest.mark.ffmpeg
def test_trimmer_finds_every_keyframe(media):
    # the test clip has a keyframe every 30 frames (1 s)
    assert trim.keyframe_times(media["h264"]) == pytest.approx([0, 1, 2, 3, 4, 5], abs=0.01)
    assert trim.keyframe_times(media["mp3"]) == []  # no picture, no keyframes


# ── Manual Multi-Splitter: a clip per chapter or per listed time ─────────────


def test_splitter_reads_a_pasted_list_of_times():
    text = "0:00 Intro\n1:30 - Verse one\n\n  2:45  \nnot a time\n1:02:03.5 | Finale\n"
    assert sp.cue_marks(text) == [
        (0.0, "Intro"),
        (90.0, "Verse one"),
        (3723.5, "Finale"),
        (165.0, ""),
    ]
    srt = "1\n00:00:05,000 --> 00:00:09,000\nHello\n\n2\n00:00:10,000 --> 00:00:12,000\nBye\n"
    assert sp.cue_marks(srt) == [(5.0, "Hello"), (10.0, "Bye")]


def test_splitter_clips_run_from_each_time_to_the_next():
    marks = [(90.0, "Two"), (0.0, "One"), (90.0, "Again"), (500.0, "Too late"), (150.0, "")]
    assert sp.cue_clips(marks, 200.0) == [
        (0.0, 90.0, "One"),
        (90.0, 150.0, "Two"),
        (150.0, 200.0, ""),
    ]
    assert sp.cue_clips([], 10.0) == []


def test_splitter_clips_from_chapters():
    chapters = [
        {"start_time": "0.000000", "end_time": "2.000000", "tags": {"title": "Opening"}},
        {"start_time": "2.000000", "end_time": "9.000000"},
        {"start_time": "bad", "end_time": "1"},
        {"start_time": "6.000000", "end_time": "6.010000", "tags": {"title": "Blip"}},
    ]
    assert sp.chapter_clips(chapters, 6.0) == [(0.0, 2.0, "Opening"), (2.0, 6.0, "")]


@pytest.mark.parametrize(
    ("n", "title", "want"),
    [
        (3, "Chorus", "_03 Chorus"),
        (12, '  AC/DC: "Live"?  ', "_12 AC DC Live"),
        (1, "", "_clip1"),
        (2, " ... ", "_clip2"),
    ],
)
def test_splitter_names_clips_after_their_titles(n, title, want):
    assert sp.suffix_for(n, title) == want


# ── The Splicer: segment lengths, and the next part of a clip ────────────────


@pytest.mark.parametrize(
    ("start", "end", "want"),
    [("0", "2.5", 2.5), ("00:01", "01:02.5", 61.5), ("1:00:00", "1:00:01", 1.0)],
)
def test_splicer_segment_length_reads_any_time(start, end, want):
    assert splicer.segment_length(start, end) == pytest.approx(want)


@pytest.mark.parametrize(("start", "end"), [("3", "2"), ("2", "2"), ("x", "2"), ("1", "")])
def test_splicer_segment_length_of_unusable_times(start, end):
    assert splicer.segment_length(start, end) is None


@pytest.mark.parametrize(
    ("end", "want"),
    [("2.5", (2.5, 10.0)), ("00:04", (4.0, 10.0)), ("10.000", (0.0, 10.0)), ("x", (0.0, 10.0))],
)
def test_splicer_following_part(end, want):
    assert splicer.following_part(end, 10.0) == want


# ── Batch Joiner: even out the volume ────────────────────────────────────────


def _quiet_copy(src: str, folder, gain: float = 0.08) -> str:
    """*src* with its sound turned right down (a clip recorded too quietly)."""
    out = str(folder / "quiet.mp4")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-i",
            src,
            "-c:v",
            "copy",
            "-af",
            f"volume={gain}",
            "-c:a",
            "aac",
            out,
        ]
    )
    return out


@pytest.mark.ffmpeg
def test_joiner_levels_only_when_asked_and_only_real_sound(media):
    pieces = [concat.Piece.of(media["h264"]), concat.Piece.of(media["vertical_noaudio"])]
    argv, _ = concat.filter_join_command(pieces, "o.mp4")
    assert "loudnorm" not in argv[argv.index("-filter_complex") + 1]
    argv, _ = concat.filter_join_command(pieces, "o.mp4", audio="level")
    graph = argv[argv.index("-filter_complex") + 1]
    assert graph.count("loudnorm=I=-16:TP=-1.5:LRA=11") == 1  # not on the made-up silence
    assert graph.index("[0:a]") < graph.index("loudnorm") < graph.index("[a0]")
    argv, _ = concat.filter_join_command(pieces, "o.mp4", audio="none")
    assert "-an" in argv


@pytest.mark.ffmpeg
def test_joiner_evens_out_a_quiet_clip(media, tmp_path):
    quiet = _quiet_copy(media["h264"], tmp_path)
    pieces = [concat.Piece.of(media["h264_b"]), concat.Piece.of(quiet)]
    out = str(tmp_path / "joined.mp4")
    venc = enc.video("h264", "low", speed="fastest", hw="off", container="mp4")
    argv, seconds = concat.filter_join_command(pieces, out, venc=venc, audio="level")
    assert ff.run(argv, duration=seconds).ok
    before = abs(_mean_db(media["h264_b"], 1.0, 3.0) - _mean_db(quiet, 1.0, 3.0))
    after = abs(_mean_db(out, 1.0, 3.0) - _mean_db(out, 7.0, 3.0))
    assert before > 15 and after < 3, (before, after)


# ── Rotate & Flip: many files at once ────────────────────────────────────────


@pytest.mark.parametrize(
    ("src", "lossless", "want"),
    [
        ("/v/phone.MOV", True, ".MOV"),
        ("/v/clip.mkv", True, ".mkv"),
        ("/v/clip.webm", True, ".mp4"),  # no orientation flag in WebM: re-encoded
        ("/v/clip.avi", True, ".mp4"),
        ("/v/phone.mov", False, ".mp4"),
    ],
)
def test_rotate_batch_keeps_the_container_only_when_lossless(src, lossless, want):
    assert rotate_flip.batch_extension(src, lossless) == want


# ── Side-by-Side: each clip from its own start ───────────────────────────────


def test_side_by_side_clip_length_counts_from_its_start():
    assert sbs.Clip("a.mp4", 10.0, True, speed=2.0, start=4.0).length == 3.0
    assert sbs.Clip("a.mp4", 10.0, True, start=12.0).length == 0.0
    clips = [sbs.Clip("a.mp4", 10.0, True, start=4.0), sbs.Clip("b.mp4", 8.0, True)]
    arr = sbs.Arrangement(layout="side", width=1280, height=720, fps="30")
    _graph, total, _audio = sbs.build_graph(clips, arr)
    assert total == 6.0  # the shortest: 10 s from 4 s in
    venc = enc.video("h264", "low", speed="fastest", hw="off", container="mp4")
    argv = sbs.sbs_cmd(clips, _graph, venc, "mp4", total, "o.mp4", audio=True)
    assert argv[argv.index("a.mp4") - 3 : argv.index("a.mp4")] == ["-ss", "4.000", "-i"]
    assert argv[argv.index("b.mp4") - 1] == "-i" and "-ss" not in argv[argv.index("a.mp4") :]


@pytest.mark.ffmpeg
def test_side_by_side_lines_up_clips_by_their_start(media, outdir):
    a = ff.probe(media["h264"])
    b = ff.probe(media["h264_b"])
    clips = [
        sbs.Clip(media["h264"], a.duration, True, start=2.5),
        sbs.Clip(media["h264_b"], b.duration, True, start=1.0),
    ]
    arr = sbs.Arrangement(layout="side", width=640, height=360, fps="30")
    graph, total, has_audio = sbs.build_graph(clips, arr)
    out = str(outdir / "lined_up.mp4")
    venc = enc.video("h264", "low", speed="fastest", hw="off", container="mp4")
    argv = sbs.sbs_cmd(clips, graph, venc, "mp4", total, out, audio=has_audio)
    assert ff.run(argv, duration=total).ok
    assert total == pytest.approx(3.0) and ff.probe(out).duration == pytest.approx(3.0, abs=0.1)


# ── Beat Sync Cutter: part of the song ───────────────────────────────────────


def test_beat_sync_uses_the_beats_of_part_of_the_song():
    beats = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0]
    assert bm.song_window(beats, 1.0, 2.5) == [0.5, 1.0]  # timed from the part's start
    assert bm.song_window(beats, 0.0, 99.0) == beats
    assert bm.music_fade(30.0) == 2.0 and bm.music_fade(4.0) == 1.0


def _job(**kw):
    venc = enc.video("h264", "low", speed="fastest", hw="off", container="mp4")
    base = {
        "segments": [],
        "music": "song.m4a",
        "size": (640, 360),
        "rate": "30/1",
        "fps": 30.0,
        "duration": 6.0,
        "venc": venc,
        "container": "mp4",
    }
    return bm.MontageJob(**{**base, **kw})


def test_beat_sync_join_reads_the_song_from_its_part_and_fades_it():
    argv = _job()._join_cmd("list.txt", "o.mp4")
    assert "-ss" not in argv and "-af" not in argv  # the whole song, as before
    argv = _job(music_start=4.0, fade_out=1.5)._join_cmd("list.txt", "o.mp4")
    assert argv[argv.index("song.m4a") - 3 : argv.index("song.m4a")] == ["-ss", "4.000", "-i"]
    assert argv[argv.index("-af") + 1] == "afade=t=out:st=4.500:d=1.500"
    assert argv[argv.index("-t") + 1] == "6.000"
