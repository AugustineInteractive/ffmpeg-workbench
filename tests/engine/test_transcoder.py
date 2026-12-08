"""Transcoder tools: Downsizer, Format Converter, Preset Manager (+ the rest as they are rebuilt)."""

import subprocess

import pytest

from core import ffmpeg as ff

# ── Preset Manager ──────────────────────────────────────────────────────────


def test_preset_templates_are_not_shell():
    from core.ops import presets as pr

    for bad in (
        "-i {INPUT} -c copy {OUTPUT} && rm -rf ~",
        "-i {INPUT} {OUTPUT} | tee x",
        "-i {INPUT} {OUTPUT} > log",
        "-i {INPUT} -c copy x.mp4",
        "-c copy {OUTPUT}",
    ):
        with pytest.raises(ValueError):
            pr.check_template(bad)
    cmd = pr.build_command(
        'ffmpeg -i {INPUT} -vf "scale=640:-2,setsar=1" {OUTPUT}', r"C:\clips\a b.mp4", "/o/x.mp4"
    )
    assert cmd[-5:] == ["-i", r"C:\clips\a b.mp4", "-vf", "scale=640:-2,setsar=1", "/o/x.mp4"]
    for p in pr.BUILT_IN:
        pr.check_template(p["cmd"])


def test_preset_sample_commands():
    from core.ops import presets as pr

    assert pr.sample_window(60.0) == (20.0, 10.0)  # a third of the way in
    assert pr.sample_window(25.0) == (25 / 3, 10.0)
    assert pr.sample_window(12.0) == (0.0, 12.0)  # short: all of it
    assert pr.sample_window(0.0) == (0.0, 10.0)
    cmd = pr.sample_command("-i {INPUT} -c:v libx264 {OUTPUT}", "a.mp4", "s.mp4", 20, 10)
    assert cmd[-9:] == [
        *("-ss", "20.000", "-t", "10.000", "-i", "a.mp4"),
        *("-c:v", "libx264", "s.mp4"),
    ]
    # the source read some other way (inside a filter): the result is cut instead
    cmd = pr.sample_command(
        "-f lavfi -i color=c=red -vf subtitles={INPUT} {OUTPUT}", "a.srt", "s.mp4", 5, 10
    )
    assert cmd[-3:] == ["-t", "10.000", "s.mp4"] and "-ss" not in cmd
    assert pr.estimated_size(1_000_000, 10, 120) == 12_000_000
    assert pr.estimated_size(1_000_000, 10, 5) == 1_000_000


def test_presets_file_corrupt_is_kept(tmp_path, monkeypatch):
    from core.ops import presets as pr

    path = tmp_path / "encode_presets.json"
    path.write_text("{not json")
    monkeypatch.setattr(pr, "presets_file", lambda: str(path))
    presets, warning = pr.load_presets()
    assert warning and len(presets) == len(pr.BUILT_IN)
    assert not path.exists() and any(
        f.name.startswith("encode_presets.json.unreadable-") for f in tmp_path.iterdir()
    )
    assert pr.save_user_presets([*presets, {"name": "Mine", "cmd": "-i {INPUT} {OUTPUT}"}]) == ""
    again, warning = pr.load_presets()
    assert not warning and again[-1]["name"] == "Mine"


# ── Format Converter ────────────────────────────────────────────────────────


@pytest.mark.ffmpeg
def test_format_converter_audio_quality(media):
    from core.ops.converter import stream_args

    info = ff.probe(media["h264"])  # AAC sound

    def args(fmt, quality, smart=True):
        return stream_args(info, fmt, smart, quality)[1]

    assert args("mp3", "standard") == args("mp3", "nonsense")  # unknown: as before
    assert "-q:a" in args("mp3", "standard") and "2" in args("mp3", "standard")
    assert args("mp3", "best")[-4:-2] == ["-b:a", "320k"]
    assert "5" in args("mp3", "small") and "128k" in args("m4a", "small", smart=False)
    assert "copy" in args("m4a", "small")  # AAC already fits M4A: copied, never made worse
    assert args("flac", "best") == args("flac", "small")  # lossless: no difference
    assert "copy" in args("mkv", "best")  # copied sound isn't touched
    assert "320k" in args("mkv", "best", smart=False)  # converted sound is
    assert "320k" not in args("mkv", "standard", smart=False)


# ── Downsizer ───────────────────────────────────────────────────────────────


def test_downsizer_plan():
    from core.ops.downsizer import Goal, plan, retry_kbps

    p = plan(Goal(10_000_000, codec="h264"), 60, (1920, 1080), 60)
    assert (
        p.fps == 30 and p.height < 1080 and p.video_kbps + p.audio_kbps < 10_000_000 * 8 / 1000 / 60
    )
    with pytest.raises(ValueError):
        plan(Goal(8_000_000), 3600, (1920, 1080), 30)
    assert retry_kbps(1000, 10_000_000, 11_000_000) < 1000


def test_downsizer_split_plan():
    from core.ops.downsizer import MAX_PARTS, Goal, looks_clean, part_names, part_spans, split_plan

    parts, p = split_plan(Goal(10_000_000), 60, (1920, 1080), 30)
    assert parts == 1 and looks_clean(p, (1920, 1080))  # a minute fits one 10 MB file
    parts, p = split_plan(Goal(10_000_000), 600, (1920, 1080), 30)
    assert 1 < parts < MAX_PARTS and min(p.width, p.height) >= 480
    assert p.video_kbps + p.audio_kbps <= 10_000_000 * 8 / 1000 / (600 / parts)
    fewer, _p = split_plan(Goal(25_000_000), 600, (1920, 1080), 30)
    assert fewer < parts  # a bigger limit needs fewer parts
    parts, p = split_plan(Goal(10_000_000), 3 * 3600, (1920, 1080), 30)
    assert parts == MAX_PARTS  # never more parts than that, even when it can't look clean
    with pytest.raises(ValueError):
        split_plan(Goal(100_000), 4 * 3600, (1920, 1080), 30)
    assert part_spans(5, 65, 3) == [(5, 25), (25, 45), (45, 65)]
    assert part_names("/v/a_small.mp4", 1) == ["/v/a_small.mp4"]
    assert part_names("/v/a_small.mp4", 2) == ["/v/a_small_part1.mp4", "/v/a_small_part2.mp4"]


# ── Resolution Scaler / Framerate Interpolator ──────────────────────────────


def test_scaler_helpers():
    from fractions import Fraction as F

    from core.ops.scaler import chunk_step, chunks, geometry

    assert chunk_step(F(30000, 1001), F(60000, 1001)) == F(1001, 30000)
    assert chunk_step(F(25), F(60)) == F(1, 5)
    pieces = chunks(10.0, F(1, 5), 4)
    assert len(pieces) == 4 and abs(sum(p[1] for p in pieces) - 10.0) < 1e-9
    assert all(abs(round(a * 5) - a * 5) < 1e-9 for a, _ in pieces)
    assert geometry((1920, 1080), (1280, 720), "fit") == ((1280, 720), (1280, 720))
    assert geometry((1440, 1080), (1920, 1080), "pad") == ((1440, 1080), (1920, 1080))


def test_scaler_blurred_fill_chain():
    from core.ops.scaler import geometry, scale_chain

    assert geometry((1280, 720), (720, 720), "blur") == ((720, 404), (720, 720))
    chain = scale_chain((1280, 720), (720, 720), "blur", "lanczos")
    assert chain.startswith("scale=720:404:")
    assert "gblur" in chain and "scale=720:720" in chain
    assert chain.endswith("overlay=(W-w)/2:(H-h)/2:format=auto")
    # the same shape as the box: nothing to fill, so no blurred copy
    assert "overlay" not in scale_chain((1280, 720), (1920, 1080), "blur", "lanczos")


def _band_brightness(path: str, crop: str) -> float:
    """Mean brightness (0-255) of the *crop* (w:h:x:y) of the first frame of *path*."""
    raw = subprocess.run(
        [
            *(ff.ffmpeg_path(), "-v", "error", "-i", path, "-frames:v", "1"),
            *("-vf", f"crop={crop},format=gray", "-f", "rawvideo", "-"),
        ],
        check=True,
        capture_output=True,
    ).stdout
    return sum(raw) / max(1, len(raw))


@pytest.mark.parametrize(
    "avg,nominal,variable,steady",
    [
        (30.0, 30.0, False, "30"),
        (29.97, 29.97, False, "29.97"),
        (23.8, 30.0, True, "30"),  # a phone slowing down in the dark: its nominal rate
        (29.87, 29.97, False, "29.97"),  # within 1%: steady enough
        (18.25, 30.0, True, "30"),
        (30.0, 60.0, True, "30"),  # jittery timestamps: the average
        (30.0, 150.0, True, "30"),
        (24.6, 90000.0, True, "25"),
        (58.0, 0.0, False, "59.94"),
    ],
)
def test_variable_frame_rate_steadied(avg, nominal, variable, steady):
    from core.ops.scaler import is_variable_rate, steady_rate

    video = ff.Stream(0, "video", fps=avg, r_fps=nominal)
    assert is_variable_rate(video) is variable
    assert steady_rate(video) == steady


# ── Proxy Generator / Encode Queue ──────────────────────────────────────────


@pytest.mark.ffmpeg
def test_proxy_burn_in_and_names(media, tmp_path):
    from core.ops import proxy as px_ops

    assert px_ops.timecode_rate(ff.probe(media["h264"])) == "30/1"
    assert px_ops.timecode_rate(ff.probe(media["h264_1080p25"])) == "25/1"
    ntsc = px_ops.burn_in_filter(str(tmp_path / "n.txt"), "01:00:00;00", "30000/1001")
    assert "timecode=01\\\\:00\\\\:00\\;00" in ntsc and "rate=30000/1001" in ntsc
    pal = px_ops.burn_in_filter(str(tmp_path / "n.txt"), "01:00:00;00", "25/1")
    assert ";" not in pal.split("timecode=")[1]  # no drop-frame counting at 25 fps
    assert "timecode=00\\\\:00\\\\:00\\\\:00" in px_ops.burn_in_filter("n.txt", None, "24/1")

    a, b, c = (str(tmp_path / f"{n}.mov") for n in "abc")
    (tmp_path / "Proxy").mkdir()
    done = str(tmp_path / "Proxy" / "a.mov")
    open(done, "wb").close()
    wanted = [(a, done), (b, str(tmp_path / "Proxy" / "b.mov")), (c, b)]
    jobs, skipped = px_ops.assign_outputs(wanted, skip_existing=True)
    assert skipped == [a] and jobs[0] == (b, str(tmp_path / "Proxy" / "b.mov"))
    assert jobs[1][1] == str(tmp_path / "b (2).mov")  # never over another source
    jobs, skipped = px_ops.assign_outputs(wanted, skip_existing=False)
    assert not skipped and jobs[0][1] == str(tmp_path / "Proxy" / "a (2).mov")


@pytest.mark.ffmpeg
@pytest.mark.parametrize(
    "vcodec,acodec,ext",
    [
        ("libx264", "aac", ".mp4"),
        ("libx265", "aac", ".mp4"),
        ("libvpx-vp9", "libopus", ".webm"),
        ("libvpx", "libvorbis", ".webm"),
        ("prores_ks", "pcm_s16le", ".mov"),
        ("dnxhd", "pcm_s16le", ".mov"),
    ],
)
def test_encode_queue_commands_run(media, tmp_path, vcodec, acodec, ext):
    from core.ops.encode_queue import EncodeJob as Job

    j = Job()
    j.src = str(tmp_path / "in.mp4")
    import subprocess

    subprocess.run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-loglevel",
            "error",
            "-t",
            "1",
            "-i",
            media["h264"],
            "-c",
            "copy",
            j.src,
        ],
        check=True,
    )
    j.out = str(tmp_path / f"out{ext}")
    j.vcodec, j.acodec, j.resolution, j.fps = vcodec, acodec, "640x360", "29.97"
    cmd = j.build_cmd()
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-800:]
    v = ff.probe(j.out, use_cache=False).require_video()
    assert (v.width, v.height) == (640, 360) and v.fps == pytest.approx(29.97, abs=0.01)


def test_encode_queue_rejects_bad_combinations():
    from core.ops.encode_queue import EncodeJob as Job

    j = Job()
    j.src, j.out = "a.mp4", "b.mp4"
    j.vcodec = "libvpx"
    with pytest.raises(ValueError):
        j.build_cmd()
    j.vcodec, j.resolution = "copy", "1280x720"
    with pytest.raises(ValueError):
        j.build_cmd()
