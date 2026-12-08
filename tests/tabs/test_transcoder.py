"""Transcoder tools: Downsizer, Format Converter, Preset Manager (+ the rest as they are rebuilt)."""

import os
import pathlib
import shutil
import subprocess
import sys

import pytest

from core import ffmpeg as ff


@pytest.fixture(scope="module")
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


def _ok(ui):
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert not ui.dialogs.warnings(), ui.dialogs.warnings()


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


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_preset_run_with_hostile_file_name(ui, media, tmp_path, outdir):
    name = 'clip"; touch wme_pwned_marker; echo $(touch wme_pwned_marker2) ".mp4'
    if sys.platform == "win32":  # no " in Windows file names: cmd.exe's own tricks instead
        name = "clip & copy nul wme_pwned_marker & echo %PATH% ^& (call wme_pwned_marker2).mp4"
    src = tmp_path / name
    shutil.copyfile(media["h264"], src)
    markers = [
        d / m
        for d in (tmp_path, pathlib.Path.cwd(), outdir)
        for m in ("wme_pwned_marker", "wme_pwned_marker2")
    ]
    ui.reset()
    tab = ui.open("Preset Manager")
    from core.ops import presets as pr

    tab._selected_idx = next(
        i for i, p in enumerate(tab.presets) if p["cmd"] == pr.BUILT_IN[5]["cmd"]
    )  # audio only
    tab.quick.src.set(str(src))
    out = str(outdir / "preset.m4a")
    tab.quick.out.set(out)
    tab.quick.run()
    ui.wait_idle(120)
    _ok(ui)
    assert not any(m.exists() for m in markers)
    info = ff.probe(out, use_cache=False)
    assert info.has_audio and not info.has_video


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


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_preset_sample_says_how_big_the_whole_file_would_be(ui, media, outdir):
    from core.ops import presets as pr

    ui.reset()
    tab = ui.open("Preset Manager")
    tab._selected_idx = next(
        i for i, p in enumerate(tab.presets) if p["cmd"] == pr.BUILT_IN[2]["cmd"]
    )  # H.265 quick compress
    tab.quick.src.set(media["h264"])
    tab.quick.out.set(str(outdir / "whole.mp4"))
    tab.quick.try_sample()
    ui.wait_idle(120)
    _ok(ui)
    sample = outdir / "whole_sample.mp4"
    assert sample.exists() and not (outdir / "whole.mp4").exists()
    assert ff.probe(str(sample), use_cache=False).duration == pytest.approx(6, abs=0.3)
    assert "whole_sample.mp4" in tab.quick.sample_lbl.cget("text")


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


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_format_converter_batch(ui, media, outdir):
    ui.reset()
    tab = ui.open("Format Converter")
    tab._clear()
    for key in ("hevc10", "vp9", "mp3"):
        tab.load_file(media[key])
    from tabs.transcoder.converter import FORMATS

    tab.fmt_var.set(FORMATS["mp4"][0])
    tab.out_dir_var.set(str(outdir))
    tab._render()
    ui.wait_idle(300)
    _ok(ui)
    outs = sorted(os.listdir(outdir))
    assert len([f for f in outs if f.endswith(".mp4")]) == 3, outs
    for f in outs:
        info = ff.probe(str(outdir / f), use_cache=False)
        assert info.has_audio and info.require_audio().codec in ("aac", "mp3")
        if info.has_video:
            assert info.require_video().codec in ("h264", "hevc")


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_format_converter_reports_failures(ui, media, outdir, tmp_path):
    bad = tmp_path / "broken.mp4"
    bad.write_bytes(b"not a video at all" * 100)
    ui.reset()
    tab = ui.open("Format Converter")
    tab._clear()
    tab.load_file(media["h264"])
    tab.load_file(str(bad))
    from tabs.transcoder.converter import FORMATS

    tab.fmt_var.set(FORMATS["mkv"][0])
    tab.out_dir_var.set(str(outdir))
    tab._render()
    ui.wait_idle(120)
    errs = ui.dialogs.errors()
    assert errs and "1 of 2" in errs[0][2]
    ui.dialogs.reset()
    assert [f for f in os.listdir(outdir) if f.endswith(".mkv")] and not [
        f for f in os.listdir(outdir) if ".part" in f
    ]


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


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_format_converter_folder_and_quality(ui, media, tmp_path):
    from tabs.transcoder.converter import FORMAT_LABELS, quality_labels

    folder = tmp_path / "in"
    folder.mkdir()
    shutil.copyfile(media["h264"], folder / "a.mp4")
    shutil.copyfile(media["h264_b"], folder / "b.mp4")
    (folder / "notes.txt").write_text("not media", encoding="utf-8")
    ui.reset()
    tab = ui.open("Format Converter")
    tab._clear()
    ui.answer_dir(str(folder))
    tab._add_folder()
    assert [os.path.basename(p) for p in tab.file_paths] == ["a.mp4", "b.mp4"]
    tab.fmt_var.set(FORMAT_LABELS["wav"])
    assert "disabled" in tab._quality_box.state()  # WAV is lossless
    tab.fmt_var.set(FORMAT_LABELS["mp3"])
    assert "disabled" not in tab._quality_box.state()
    tab.audio_quality_var.set(quality_labels()["best"])
    out = tmp_path / "out"
    tab.out_dir_var.set(str(out))
    tab._render()
    ui.wait_idle(240)
    _ok(ui)
    for name in ("a.mp3", "b.mp3"):
        a = ff.probe(str(out / name), use_cache=False).require_audio()
        assert a.codec == "mp3" and a.bit_rate == 320_000
    tab.audio_quality_var.set(quality_labels()["standard"])
    tab.fmt_var.set(FORMAT_LABELS["mp4"])
    tab.out_dir_var.set("")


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


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("speed", ["quality", "fast"])
def test_downsizer_hits_target(ui, media, outdir, speed):
    ui.reset()
    tab = ui.open("Universal Downsizer")
    tab.src_row.set(media["h264_1080p25"])
    ui.pump(0.4)
    from tabs.transcoder.downsizer import TARGETS

    tab.target_var.set(list(TARGETS)[-1])  # custom
    tab._target_mb.set("0.5")
    tab.speed_var.set(speed)
    out = str(outdir / f"small_{speed}.mp4")
    tab.out_row.set(out)
    tab._start_render()
    ui.wait_idle(300)
    _ok(ui)
    assert os.path.getsize(out) <= 500_000
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.duration == pytest.approx(
        ff.duration_of(media["h264_1080p25"]), abs=0.2
    )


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


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_downsizer_splits_into_parts(ui, media, outdir):
    ui.reset()
    tab = ui.open("Universal Downsizer")
    tab.src_row.set(media["h264_1080p25"])
    ui.pump(0.4)
    from tabs.transcoder.downsizer import TARGETS

    tab.target_var.set(list(TARGETS)[-1])  # custom
    tab._target_mb.set("0.2")
    tab._split.set(True)
    tab._show_plan()
    assert "2" in tab.plan_lbl.cget("text").splitlines()[0]
    tab.out_row.set(str(outdir / "small.mp4"))
    tab._start_render()
    ui.wait_idle(300)
    _ok(ui)
    assert sorted(os.listdir(outdir)) == ["small_part1.mp4", "small_part2.mp4"]
    total = 0.0
    for name in ("small_part1.mp4", "small_part2.mp4"):
        assert os.path.getsize(outdir / name) <= 200_000
        info = ff.probe(str(outdir / name), use_cache=False)
        assert info.has_video and info.has_audio
        total += info.duration
    assert total == pytest.approx(ff.duration_of(media["h264_1080p25"]), abs=0.3)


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


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("shape,dark", [("blur", False), ("pad", True)])
def test_resolution_scaler_fills_the_sides(ui, media, outdir, shape, dark):
    """A wide video in a square: black bars, or a blurred copy of the picture."""
    from tabs.transcoder.scaler import SHAPES, SIZES

    ui.reset()
    tab = ui.open("Resolution Scaler")
    tab.src_row.set(media["h264"])
    ui.pump(0.3)
    tab.size_var.set(list(SIZES)[-1])  # Custom size
    tab.w_var.set("720")
    tab.h_var.set("720")
    tab.shape_var.set(SHAPES[shape])
    out = str(outdir / f"square_{shape}.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _ok(ui)
    v = ff.probe(out, use_cache=False).require_video()
    assert (v.width, v.height) == (720, 720)
    top = _band_brightness(out, "720:120:0:0")
    assert (top < 24) if dark else (top > 40), top


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize(
    "size,shape,want",
    [("Twice the size (×2)", "fit", (2560, 1440)), ("480p (854×480)", "pad", (854, 480))],
)
def test_resolution_scaler(ui, media, outdir, size, shape, want):
    from tabs.transcoder.scaler import SHAPES

    ui.reset()
    tab = ui.open("Resolution Scaler")
    tab.src_row.set(media["h264"])
    ui.pump(0.3)
    tab.size_var.set(size)
    tab.shape_var.set(SHAPES[shape])
    out = str(outdir / f"scaled_{shape}.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _ok(ui)
    v = ff.probe(out, use_cache=False).require_video()
    assert (v.width, v.height) == want


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("slowmo", [False, True])
def test_fps_interpolator(ui, media, outdir, slowmo):
    ui.reset()
    tab = ui.open("Framerate Interpolator")
    tab.src_row.set(media["h264"])
    ui.pump(0.3)
    tab.fps_var.set("60")
    tab.slowmo_var.set(slowmo)
    tab.factor_var.set("2")
    out = str(outdir / f"interp_{slowmo}.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(600)
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    src_dur = ff.duration_of(media["h264"])
    assert info.require_video().fps == pytest.approx(60, abs=0.1)
    assert info.duration == pytest.approx(src_dur * (2 if slowmo else 1), abs=0.15)
    if info.has_audio:
        assert (
            info.require_audio().duration == pytest.approx(info.duration, abs=0.2)
            if info.require_audio().duration
            else True
        )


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


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_fps_interpolator_makes_a_variable_rate_steady(ui, media, tmp_path):
    """A source whose frames come unevenly gets a note and a button; the button
    sets up a constant rate, and the result has one."""
    from tabs.transcoder.scaler import FPS_METHODS

    src = str(tmp_path / "uneven.mp4")
    subprocess.run(
        [
            *(ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30"),
            *("-t", "4", "-vf", "select='not(between(n,20,45))*not(between(n,70,90))'"),
            *("-fps_mode", "vfr", "-c:v", "libx264", "-pix_fmt", "yuv420p", src),
        ],
        check=True,
        capture_output=True,
    )
    ui.reset()
    tab = ui.open("Framerate Interpolator")
    tab.src_row.set(media["h264"])  # steady: no note
    ui.pump(0.5)
    assert not tab.steady_row.winfo_ismapped()
    tab.src_row.set(src)
    for _ in range(60):  # the frames are read in the background: a slow machine takes a while
        ui.pump(0.25)
        if tab.steady_row.winfo_ismapped():
            break
    assert tab.steady_row.winfo_ismapped()
    assert "30" in tab.steady_btn.cget("text")
    tab.slowmo_var.set(True)
    tab.steady_btn.invoke()
    assert tab.fps_var.get() == "30"
    assert tab.method_var.get() == FPS_METHODS["dup"]
    assert not tab.slowmo_var.get()
    out = str(tmp_path / "steady.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _ok(ui)
    v = ff.probe(out, use_cache=False).require_video()
    assert v.fps == pytest.approx(30, abs=0.05)
    assert v.r_fps == pytest.approx(30, abs=0.05)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_fps_interpolator_in_pieces(ui, media, tmp_path):
    """A long enough clip is interpolated in pieces side by side, then joined."""
    src = str(tmp_path / "twelve.mp4")
    subprocess.run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-stream_loop",
            "1",
            "-i",
            media["h264"],
            "-t",
            "12",
            "-c",
            "copy",
            src,
        ],
        check=True,
        capture_output=True,
    )
    ui.reset()
    tab = ui.open("Framerate Interpolator")
    tab.src_row.set(src)
    ui.pump(0.3)
    tab.fps_var.set("50")
    tab.slowmo_var.set(False)
    tab.parallel_var.set(True)
    out = str(tmp_path / "pieces.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(900)
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    assert info.require_video().fps == pytest.approx(50, abs=0.1)
    assert info.duration == pytest.approx(12, abs=0.3)


# ── Proxy Generator / Encode Queue ──────────────────────────────────────────


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_proxy_generator(ui, media, tmp_path):
    src = tmp_path / "A001_C002.mp4"
    shutil.copyfile(media["h264_1080p25"], src)
    ui.reset()
    tab = ui.open("Proxy Generator")
    tab._clear()
    tab.load_file(str(src))
    tab._render()
    ui.wait_idle(240)
    _ok(ui)
    out = tmp_path / "Proxy" / "A001_C002.mov"
    info = ff.probe(str(out), use_cache=False)
    assert info.require_video().codec == "prores" and (
        info.require_video().width,
        info.require_video().height,
    ) == (960, 540)
    assert info.require_audio().codec == "pcm_s16le"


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


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_proxy_burns_in_name_and_timecode_and_skips_done_clips(ui, media, tmp_path):
    from tabs.transcoder.proxy import PRESET_LABELS

    src = tmp_path / "A001_C003.mov"
    subprocess.run(
        [
            ff.ffmpeg_path(),
            "-v",
            "error",
            "-i",
            media["h264"],
            "-c",
            "copy",
            "-timecode",
            "01:00:00:00",
            str(src),
        ],
        check=True,
        timeout=60,
    )
    ui.reset()
    tab = ui.open("Proxy Generator")
    tab._clear()
    tab.load_file(str(src))
    tab.preset_var.set(PRESET_LABELS["h264"])
    tab.place_var.set("suffix")
    tab.suffix_var.set("_plain")
    tab._render()
    ui.wait_idle(240)
    tab.place_var.set("folder")
    tab.burn_in_var.set(True)
    tab._render()
    ui.wait_idle(240)
    _ok(ui)
    plain, burnt = tmp_path / "A001_C003_plain.mp4", tmp_path / "Proxy" / "A001_C003.mp4"
    from core.ops.proxy import source_timecode

    assert source_timecode(ff.probe(str(burnt), use_cache=False)) == "01:00:00:00"

    def grab(path, crop):
        r = subprocess.run(
            [
                ff.ffmpeg_path(),
                "-v",
                "error",
                "-ss",
                "1",
                "-i",
                str(path),
                "-frames:v",
                "1",
                "-vf",
                f"{crop},scale=16:16,format=gray",
                "-f",
                "rawvideo",
                "-",
            ],
            capture_output=True,
            timeout=60,
        )
        return r.stdout

    def diff(crop):
        a, b = grab(plain, crop), grab(burnt, crop)
        return sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a)

    assert diff("crop=iw/3:ih/3:0:0") < 4  # the top: untouched
    assert diff("crop=iw/3:ih/12:0:ih*11/12") > 15  # bottom left: the name
    assert diff("crop=iw/3:ih/12:iw*2/3:ih*11/12") > 15  # bottom right: the timecode

    tab.skip_var.set(True)  # run again: the clip has its proxy now
    tab._render()
    ui.wait_idle(60)
    infos = [d for d in ui.dialogs.log if d[0] == "showinfo"]
    assert infos and "nothing to do" in infos[-1][2]
    assert sorted(os.listdir(tmp_path / "Proxy")) == ["A001_C003.mp4"]
    tab.burn_in_var.set(False)
    tab.skip_var.set(False)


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


@pytest.mark.gui
def test_encode_queue_retries_a_failed_job(ui):
    """Retry runs a failed job again, in place of the failed entry."""
    from core.queue_manager import RenderQueueManager

    q = RenderQueueManager.get_instance()
    ui.reset()
    q.clear_finished()
    tab = ui.open("Encode Queue")
    tries = []

    def flaky(progress_cb, cancel_fn):
        tries.append(1)
        return 1 if len(tries) == 1 else 0

    bad = q.enqueue("flaky job", work=flaky)
    ui.wait_idle(30)
    task = q.get_task(bad)
    assert task is not None and task.status == "failed"
    ui.dialogs.reset()  # the failure's own message
    assert tab.retry() == 1  # nothing chosen: every failed job
    ui.wait_idle(30)
    names = [tab.tree.set(iid, "name") for iid in tab.tree.get_children()]
    assert names.count("flaky job") == 1 and len(tries) == 2
    assert tab.retry() == 0 and ui.dialogs.log[-1][0] == "showinfo"  # nothing failed now
    q.clear_finished()


@pytest.mark.gui
def test_encode_queue_reorders_waiting_jobs(ui):
    """Move up / Move down change which waiting job runs next."""
    import threading

    from core.queue_manager import RenderQueueManager

    q = RenderQueueManager.get_instance()
    if q._parallel() != 1:
        pytest.skip("one job at a time decides the order")
    ui.reset()
    q.clear_finished()
    tab = ui.open("Encode Queue")
    gate, ran = threading.Event(), []

    def blocker(progress_cb, cancel_fn):
        gate.wait(20)
        return 0

    def job(name):
        return lambda progress_cb, cancel_fn: ran.append(name) and 0

    q.enqueue("blocker", work=blocker)
    ids = [q.enqueue(n, work=job(n)) for n in ("one", "two", "three")]
    ui.pump(0.3)
    tab.tree.selection_set(ids[2])
    tab.move_up()
    tab.move_up()
    ui.pump(0.2)
    waiting = [tab.tree.set(i, "name") for i in tab.tree.get_children()][-3:]
    assert waiting == ["three", "one", "two"]
    tab.move_down()
    ui.pump(0.2)
    assert [tab.tree.set(i, "name") for i in tab.tree.get_children()][-3:] == [
        "one",
        "three",
        "two",
    ]
    gate.set()
    ui.wait_idle(30)
    assert ran == ["one", "three", "two"]
    q.clear_finished()
