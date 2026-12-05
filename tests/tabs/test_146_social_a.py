"""1.4.6 additions to the Social & format tools (group social-a)."""

import itertools
import os
import re

import pytest

from core import ffmpeg as ff
from core.ops import shortifier as shortifier_ops
from tabs.social import gif_maker as gif_page
from tabs.social import shortifier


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


# --- The Shortifier: start part-way in -------------------------------------------


@pytest.mark.parametrize(
    "duration,limit,how,start,plan",
    [
        (30, 60, "trim", 0, (1.0, None, 30)),
        (90, 60, "trim", 0, (1.0, 60, 60)),
        (90, 60, "trim", 40, (1.0, None, 50)),  # what's left fits
        (200, 60, "trim", 20, (1.0, 60, 60)),
        (90, 60, "keep", 10, (1.0, None, 80)),
        (90, 0, "trim", 10, (1.0, None, 80)),  # no limit
        (
            130,
            60,
            "speed",
            10,
            (pytest.approx(2.004, abs=0.01), None, pytest.approx(59.88, abs=0.1)),
        ),
        (600, 60, "speed", 0, (4.0, 60, 60)),  # capped, then trimmed
    ],
)
def test_shortifier_plan_length(duration, limit, how, start, plan):
    assert tuple(shortifier_ops.plan_length(duration, limit, how, start)) == plan


def test_shortifier_start_args():
    assert shortifier_ops.start_args(0) == []
    assert shortifier_ops.start_args(2.5) == ["-ss", "2.500"]


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_shortifier_starts_part_way(ui, media, outdir, monkeypatch):
    monkeypatch.setitem(
        shortifier_ops.PLATFORMS, "story", shortifier_ops.Platform("Story", 1080, 1920, 3)
    )
    ui.reset()
    tab = ui.open("The Shortifier")
    _src(ui, tab, media["h264"])  # 6 s
    tab.platform_var.set(shortifier.platform_label("story"))
    tab.start.var.set("4")
    out = str(outdir / "short_from_4.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    tab.start.var.set("0")
    tab.platform_var.set(shortifier.platform_label("shorts"))
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(2.0, abs=0.15)  # 4 s in, 2 s left (under the 3 s limit)


@pytest.mark.gui
def test_shortifier_start_past_the_end_is_refused(ui, media, outdir):
    ui.reset()
    tab = ui.open("The Shortifier")
    _src(ui, tab, media["h264"])
    tab.start.var.set("1:00")
    tab.out_row.set(str(outdir / "never.mp4"))
    tab._render()
    tab.start.var.set("0")
    assert ui.dialogs.warnings()
    assert not (outdir / "never.mp4").exists()


# --- Auto-Cropper: trim the edges too ---------------------------------------------


def test_auto_cropper_trim_edges():
    from core.ops.auto_cropper import trim_edges

    assert trim_edges((160, 90, 960, 540), 0, 1280, 720) == (160, 90, 960, 540)
    assert trim_edges(None, 0, 1280, 720) is None
    assert trim_edges((160, 90, 960, 540), 4, 1280, 720) == (164, 94, 952, 532)
    assert trim_edges((160, 90, 960, 540), 3, 1280, 720) == (164, 94, 952, 532)  # kept even
    assert trim_edges(None, 10, 1281, 721) == (10, 10, 1260, 700)  # no bars: the whole frame
    with pytest.raises(ValueError):
        trim_edges(None, 30, 64, 64)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_auto_cropper_trims_edges_without_bars(ui, media, outdir):
    ui.reset()
    tab = ui.open("Auto-Cropper")
    _src(ui, tab, media["h264"])
    ui.wait_for(lambda: str(tab.btn_detect.cget("state")) == "normal", 60)
    w, h = ff.probe(media["h264"]).require_video().display_size
    tab.edge_var.set("8")
    out = str(outdir / "edges.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(120)
    tab.edge_var.set("0")
    _ok(ui)
    assert ff.probe(out, use_cache=False).require_video().display_size == (w - 16, h - 16)


@pytest.mark.gui
def test_auto_cropper_refuses_too_much_trim(ui, media, outdir):
    ui.reset()
    tab = ui.open("Auto-Cropper")
    _src(ui, tab, media["h264"])
    ui.wait_for(lambda: str(tab.btn_detect.cget("state")) == "normal", 60)
    tab.edge_var.set("4000")
    tab.out_row.set(str(outdir / "never.mp4"))
    tab._render()
    tab.edge_var.set("0")
    assert ui.dialogs.warnings()
    assert not (outdir / "never.mp4").exists()


# --- Pro GIF Maker: smooth loop ---------------------------------------------------


def test_gif_loop_blend():
    from core.ops.gif_maker import Animation, look_filters, loop_blend

    assert loop_blend(4) == 0.5
    assert loop_blend(1) == 0.25
    assert loop_blend(0.3) == 0.0
    look = Animation(15, 480, seamless=True)
    assert look.length(4) == pytest.approx(3.5)
    f = look_filters(look, 480, 4)
    assert "trim=start=0.500" in f and "trim=end=0.500" in f
    assert "xfade=transition=fade:duration=0.500:offset=3.000," in f
    fast = Animation(15, 480, speed=2.0, seamless=True)
    assert fast.length(4) == pytest.approx(1.5)  # 2 s of animation, 0.5 s blended
    # a boomerang loops smoothly already: no blend
    boom = Animation(15, 480, boomerang=True, seamless=True)
    assert boom.length(2) == 4 and "xfade" not in look_filters(boom, 480, 2)
    assert "xfade" not in look_filters(Animation(15, 480), 480, 4)


def _wrap_jump(path):
    """How much the picture jumps when *path* starts again, against its biggest
    step from one frame to the next."""
    import subprocess

    vf = "scale=32:18,format=gray"
    cmd = [ff.ffmpeg_path(), "-v", "error", "-i", path, "-vf", vf, "-f", "rawvideo", "-"]
    data = subprocess.run(cmd, capture_output=True, check=True, timeout=60).stdout
    n = 32 * 18
    frames = [data[i : i + n] for i in range(0, len(data) - n + 1, n)]

    def diff(a, b):
        return sum(abs(x - y) for x, y in zip(a, b, strict=True)) / n

    steps = [diff(a, b) for a, b in itertools.pairwise(frames)]
    return diff(frames[-1], frames[0]) / max(steps)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_gif_smooth_loop(ui, media, outdir):
    ui.reset()
    tab = ui.open("Pro GIF Maker")
    _src(ui, tab, media["h264"])
    tab.format.value = gif_page.AnimFormat.GIF
    tab.limit_var.set("")
    tab.dur_var.set("2")
    jumps = {}
    for smooth in (False, True):
        tab.seamless_var.set(smooth)
        out = str(outdir / f"loop_{smooth}.gif")
        tab.out_row.set(out)
        tab._render()
        ui.wait_idle(240)
        _ok(ui)
        jumps[smooth] = _wrap_jump(out)
        length = ff.probe(out, use_cache=False).duration
        assert length == pytest.approx(1.5 if smooth else 2.0, abs=0.15)
    tab.seamless_var.set(False)
    assert jumps[True] < 1.2 < jumps[False], jumps  # smooth: no bigger than a frame's step


# --- WebM Maker: AV1 ----------------------------------------------------------------


def _av1(**kw):
    from core.ops import webm

    choices = webm.Advanced(
        codec="AV1",
        cpu_used=3,
        deadline="good",
        two_pass=True,
        tile_columns="2",
        row_mt=True,
        pixfmt=kw.pop("pixfmt", "source"),
    )
    src = webm.Source(width=1280, height=720, fps=30, pixfmt="yuv420p", has_audio=True)
    return webm.advanced_job(choices, 0, 4, src, **kw)


def test_webm_av1_job():
    from core.ops import webm

    job, warn = _av1(crf=31)
    assert warn is None
    assert job.video[:2] == ("-c:v", "libsvtav1")
    assert job.video[2:4] == ("-crf", "31") and "-b:v" not in job.video
    assert not job.two_pass  # SVT-AV1 has no two-pass at a quality
    assert job.video[job.video.index("-preset") + 1] == "6"
    assert "-tile-columns" not in job.video and "-cpu-used" not in job.video
    capped, _ = _av1(bitrate=300, cap_bytes=200_000)
    assert capped.video[2:4] == ("-b:v", "{BITRATE}k") and capped.cap_bytes == 200_000
    assert capped.two_pass
    assert webm.svt_preset(0) == 2 and webm.svt_preset(8) == 12
    # AV1 has no transparency or 4:4:4: said, and 4:2:0 used
    job, warn = _av1(crf=31, pixfmt="yuva420p")
    assert warn and job.video[job.video.index("-pix_fmt") + 1] == "yuv420p"
    assert webm.resolve_pixfmt("source", "yuv420p10le", "AV1") == ("yuv420p10le", None)
    assert webm.resolve_pixfmt("source", "yuv444p", "AV1")[0] == "yuv420p"
    assert webm.resolve_pixfmt("yuv444p", "", "VP9") == ("yuv444p", None)  # VP9 unchanged


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("limited", [True, False])
def test_webm_av1(ui, media, outdir, limited):
    import os

    ui.reset()
    tab = ui.open("WebM Maker")
    tab.src_var.set(media["h264"])
    ui.wait_for(lambda: tab.loaded.duration > 0, 30)
    tab.notebook.select(1)
    tab.codec.codec.set("AV1")
    tab.target.limit_on.set(limited)
    tab.target.size_mb.set("0.25")
    tab.target.quality.set(tab.target.quality.get())
    out = str(outdir / f"av1_{limited}.webm")
    tab.out_row.set(out)
    tab._start_render()
    ui.wait_idle(300)
    tab.codec.codec.set("VP9")
    tab.target.limit_on.set(True)
    tab.target.size_mb.set("8")
    tab.notebook.select(0)
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    assert info.require_video().codec == "av1" and info.require_audio().codec == "opus"
    if limited:
        assert os.path.getsize(out) <= 0.25 * 1024 * 1024


# --- Watermarker: tiled across the picture ----------------------------------------


def test_watermark_tile_spots():
    from core.ops import text_watermark as tw

    spots = tw.tile_spots(1920, 1080, 300, 60)
    assert 20 < len(spots) <= tw.MAX_TILES
    xs, ys = [x for x, _ in spots], [y for _, y in spots]
    assert min(xs) < 0 and max(xs) > 1920 and min(ys) < 0 and max(ys) > 1080  # past every edge
    rows = sorted({y for y in ys})
    first = sorted(x for x, y in spots if y == rows[0])
    second = sorted(x for x, y in spots if y == rows[1])
    assert second[0] - first[0] == pytest.approx((first[1] - first[0]) / 2)  # brick pattern
    assert len(tw.tile_spots(3840, 2160, 10, 10)) <= tw.MAX_TILES  # a tiny mark is capped
    mark = tw.TextMark(text="SAMPLE", place="tile", angle=30, ranges=[(0, 2), (5, 6)])
    events = len(tw.build_script(mark, 1920, 1080, 10).events)
    assert events == len(tw.tile_spots(1920, 1080, *_text_size(mark))) * 2


def _text_size(mark):
    from core import ass

    px = max(8, round(mark.size))
    return ass.text_width(mark.text, px, bold=mark.bold), px * 1.2


def _quadrant_change(a, b):
    """How much each quarter of the picture differs between two images."""
    import subprocess

    def grey(path):
        cmd = [ff.ffmpeg_path(), "-v", "error", "-ss", "0.5", "-i", path, "-frames:v", "1"]
        cmd += ["-vf", "scale=2:2:flags=area,format=gray", "-f", "rawvideo", "-"]
        return subprocess.run(cmd, capture_output=True, check=True, timeout=60).stdout

    return [abs(x - y) for x, y in zip(grey(a), grey(b), strict=True)]


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_watermark_tiled(ui, media, outdir):
    from core.ops import text_watermark as tw

    ui.reset()
    tab = ui.open("Watermarker")
    _src(ui, tab, media["h264"])
    tab.text_var.set("SAMPLE")
    tab.place_var.set(tw.PLACES["tile"])
    tab._place_picked()
    assert tab.angle_var.get() == "-30"  # a tiled mark is set at a slant
    tab.opacity_var.set(1.0)
    tab.col_btn.set("#FF00FF")
    tab.always_var.set(True)
    out = str(outdir / "wm_tiled.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    tab.place_var.set(tw.PLACES["br"])
    tab.angle_var.set("0")
    _ok(ui)
    assert min(_quadrant_change(media["h264"], out)) >= 3  # every quarter is marked


# --- Image Watermark: see-through logo background ---------------------------------


def test_logo_clear_filter():
    from core.ops import image_watermark as iw

    assert iw.clear_filter("") == "" and iw.clear_filter("pink") == ""
    assert iw.clear_filter("white") == ",format=rgba,colorkey=0xFFFFFF:0.15:0.1"
    plain = iw.logo_graph(1280, 720, iw.Logo(pct=15))
    assert "colorkey" not in plain and "lanczos,format=rgba" in plain
    cleared = iw.logo_graph(1280, 720, iw.Logo(pct=15, clear="black", opacity=0.5))
    assert "colorkey=0x000000" in cleared
    assert cleared.index("colorkey") < cleared.index("colorchannelmixer")  # then made fainter


def _grey_at(path, x, y):
    import subprocess

    cmd = [ff.ffmpeg_path(), "-v", "error", "-ss", "0.5", "-i", path, "-frames:v", "1"]
    cmd += ["-vf", f"crop=4:4:{x}:{y},format=gray", "-f", "rawvideo", "-"]
    data = subprocess.run(cmd, capture_output=True, check=True, timeout=60).stdout
    return sum(data) / len(data)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_logo_white_background_made_see_through(ui, outdir, tmp_path):
    from core.ops import image_watermark as iw

    dark = str(tmp_path / "dark.mp4")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=0x101010:s=640x360:d=2",
            "-pix_fmt",
            "yuv420p",
            dark,
        ]
    )
    logo = str(tmp_path / "logo.jpg")  # a red square on a white JPG
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=white:s=200x200",
            "-vf",
            "drawbox=x=60:y=60:w=80:h=80:c=red:t=fill",
            "-frames:v",
            "1",
            logo,
        ]
    )
    ui.reset()
    tab = ui.open("Image Watermark")
    _src(ui, tab, dark)
    tab.logo_row.set(logo)
    tab.place_var.set(iw.POSITIONS["c"].label)
    tab.size_var.set(50)  # 320 px wide: x 160-480, y 20-340
    tab.opacity_var.set(1.0)
    seen = {}
    for clear in ("", "white"):
        tab.clear_var.set(clear)
        out = str(outdir / f"logo_{clear or 'kept'}.mp4")
        tab.out_row.set(out)
        tab._render()
        ui.wait_idle(240)
        _ok(ui)
        seen[clear] = (_grey_at(out, 180, 40), _grey_at(out, 318, 178))  # background, red middle
    tab.clear_var.set("")
    tab.size_var.set(15)
    tab.opacity_var.set(0.85)
    tab.place_var.set(iw.POSITIONS["br"].label)
    assert seen[""][0] > 200  # the white shows
    assert seen["white"][0] < 40  # now see-through: the dark video shows
    assert seen["white"][1] == pytest.approx(seen[""][1], abs=12)  # the red mark itself stays


# --- Hard-Subber: shift the subtitles' timing -------------------------------------


def test_subtitles_shifted():
    from core.ops.subtitles import shifted

    assert shifted("subtitles=a.srt", 0) == "subtitles=a.srt"
    assert shifted("subtitles=a.srt", 2) == (
        "setpts=PTS-2.000/TB,subtitles=a.srt,setpts=PTS+2.000/TB"
    )
    assert shifted("subtitles=a.srt", -1.5) == (
        "setpts=PTS+1.500/TB,subtitles=a.srt,setpts=PTS-1.500/TB"
    )


def _brightest(path, at):
    import subprocess

    cmd = [ff.ffmpeg_path(), "-v", "error", "-ss", str(at), "-i", path, "-frames:v", "1"]
    cmd += ["-vf", "format=gray", "-f", "rawvideo", "-"]
    return max(subprocess.run(cmd, capture_output=True, check=True, timeout=60).stdout)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_hard_subber_shift(ui, outdir, tmp_path):
    dark = str(tmp_path / "dark.mp4")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=640x360:d=6",
            "-pix_fmt",
            "yuv420p",
            dark,
        ]
    )
    subs = tmp_path / "s.srt"
    subs.write_text("1\n00:00:00,500 --> 00:00:03,000\nHello there\n", encoding="utf-8")
    ui.reset()
    tab = ui.open("Hard-Subber")
    _src(ui, tab, dark)
    tab.sub_row.set(str(subs))
    tab.shift_var.set("2")  # now 2.5 - 5.0
    ui.pump(0.6)
    out = str(outdir / "shifted.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _ok(ui)
    tab.shift_var.set("abc")
    tab.out_row.set(str(outdir / "never.mp4"))
    tab._render()
    refused = bool(ui.dialogs.warnings())
    ui.dialogs.reset()
    tab.shift_var.set("0")
    assert refused and not (outdir / "never.mp4").exists()
    assert ff.probe(out, use_cache=False).duration == pytest.approx(6, abs=0.1)
    assert _brightest(out, 1.0) < 40  # not yet
    assert _brightest(out, 3.5) > 200  # later than in the file


# --- Auto-Subtitles: only part of the file ----------------------------------------

WHISPER_ASSETS = os.environ.get("CROSSFADER_TEST_WHISPER_DIR", "")


def test_whisper_offset_args():
    from core import whisper

    assert whisper.offset_args(0) == []
    assert whisper.offset_args(4.25) == ["-ot", "4250"]


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_auto_subs_part_after_the_end_is_refused(ui, media, outdir):
    from core import whisper

    if not whisper.cli_path():
        pytest.skip("no whisper-cli")
    ui.reset()
    tab = ui.open("Auto-Subtitles")
    _src(ui, tab, media["h264"])  # 6 s
    tab.part.set(10, None)
    tab.out_row.set(str(outdir / "never.srt"))
    tab._run()
    tab.part.start.var.set("")
    assert ui.dialogs.warnings()
    assert not (outdir / "never.srt").exists()


@pytest.mark.skipif(
    not (WHISPER_ASSETS and os.path.isfile(os.path.join(WHISPER_ASSETS, "jfk.wav"))),
    reason="set CROSSFADER_TEST_WHISPER_DIR (ggml-base-q5_1.bin + jfk.wav)",
)
@pytest.mark.gui
@pytest.mark.ffmpeg
def test_auto_subs_only_part(ui, outdir):
    import shutil

    from core import whisper

    shutil.copyfile(os.path.join(WHISPER_ASSETS, "ggml-base-q5_1.bin"), whisper.model_path("base"))
    with open(whisper.model_path("base") + ".ok", "w") as fh:
        fh.write("test\n")
    ui.reset()
    tab = ui.open("Auto-Subtitles")
    _src(ui, tab, os.path.join(WHISPER_ASSETS, "jfk.wav"))
    tab.models.fill("base")
    tab.part.set(4, 8)
    out = str(outdir / "part.srt")
    tab.out_row.set(out)
    tab._run()
    ui.wait_idle(300)
    tab.part.set(None, None)
    _ok(ui)
    text = open(out, encoding="utf-8").read()
    times = re.findall(r"(\d\d):(\d\d):(\d\d),(\d\d\d) -->", text)
    starts = [int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000 for h, m, s, ms in times]
    assert starts and min(starts) >= 3.9  # the whole file's times, from the part's start
    assert "fellow" not in text.lower()  # the words before 4 s are left out
    assert "country" in text.lower()


# --- Subtitle Converter: leave out the hearing-impaired text ----------------------

SDH_SRT = """1
00:00:01,000 --> 00:00:02,000
[DOOR SLAMS]

2
00:00:02,500 --> 00:00:04,000
JOHN: Where were you?
(sighs) I waited.

3
00:00:04,500 --> 00:00:05,000
- MARY: At work.
- (laughing) Really?

4
00:00:05,500 --> 00:00:06,000
♪ ♪

5
00:00:06,500 --> 00:00:07,000
I said: (quietly) no. It's 3:30.
"""


@pytest.mark.parametrize(
    "line,clean",
    [
        ("[DOOR SLAMS]", ""),
        ("JOHN: Where were you?", "Where were you?"),
        ("(sighs) I waited.", "I waited."),
        ("- MARY: At work.", "- At work."),
        ("- (laughing) Really?", "- Really?"),
        ("♪ ♪", ""),
        ("♪ Happy birthday ♪", "♪ Happy birthday ♪"),  # sung words stay
        ("I said: (quietly) no. It's 3:30.", "I said: no. It's 3:30."),
        ("DR. SMITH: Next!", "Next!"),
        ("{\\i1}NARRATOR: Long ago", "{\\i1}Long ago"),
        ("OK.", "OK."),
        ("-", ""),
    ],
)
def test_clean_line(line, clean):
    from core.ops.subconvert import clean_line

    assert clean_line(line) == clean


def test_clean_hearing_impaired_formats():
    from core.ops.subconvert import clean_hearing_impaired

    srt = clean_hearing_impaired(SDH_SRT, "srt")
    assert srt.startswith("1\n00:00:02,500 --> 00:00:04,000\nWhere were you?\nI waited.\n")
    assert "3\n00:00:06,500" in srt and "4\n" not in srt  # empty cues gone, renumbered
    vtt = "WEBVTT\n\nintro\n00:00:01.000 --> 00:00:02.000\n[MUSIC]\n\n00:00:03.000 --> 00:00:04.000\nBOB: Hi\n"
    assert clean_hearing_impaired(vtt, "vtt") == "WEBVTT\n\n00:00:03.000 --> 00:00:04.000\nHi\n"
    ass = (
        "[Events]\nDialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,[THUNDER]\n"
        "Dialogue: 0,0:00:03.00,0:00:04.00,Default,,0,0,0,,ANN: Hello, you.\\N(gasps) Oh!\n"
    )
    assert clean_hearing_impaired(ass, "ass") == (
        "[Events]\nDialogue: 0,0:00:03.00,0:00:04.00,Default,,0,0,0,,Hello, you.\\NOh!\n"
    )


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_subtitle_converter_hearing_impaired(ui, outdir, tmp_path):
    src = tmp_path / "sdh.srt"
    src.write_text(SDH_SRT, encoding="utf-8")
    ui.reset()
    tab = ui.open("Subtitle Converter")
    tab.load_file(str(src))
    ui.pump(0.3)
    tab.clean_var.set(True)
    tab.fmt_var.set("vtt")
    tab._fmt_changed()
    out = str(outdir / "clean.vtt")
    tab.out_row.var.set(out)
    tab._convert()
    ui.wait_idle(60)
    tab.clean_var.set(False)
    tab.fmt_var.set("srt")
    _ok(ui)
    text = open(out, encoding="utf-8").read()
    assert text.startswith("WEBVTT")
    assert "Where were you?" in text and "JOHN" not in text and "[DOOR" not in text
    assert "00:00:01.000" not in text  # the cue that was only a sound is gone


# --- Animated Titles: a card per chapter ------------------------------------------


def test_chapter_cards():
    from core.ops.titles import chapter_cards

    chapters = [
        {"start_time": "0.000000", "end_time": "10.0", "tags": {"title": "Intro"}},
        {"start_time": "10.0", "end_time": "11.0", "tags": {}},  # short: up until just before
        {"start_time": "11.0", "end_time": "11.3"},  # too short for a card
        {"start_time": "20", "end_time": "60", "tags": {"title": "  "}},
    ]
    cards = chapter_cards(chapters, untitled="Part {n}", length=3)
    assert [(c.style, c.line1, c.start, c.duration) for c in cards] == [
        ("chapter", "Intro", 0.0, 3),
        ("chapter", "Part 2", 10.0, pytest.approx(0.8)),
        ("chapter", "Part 4", 20.0, 3),
    ]
    assert chapter_cards([]) == []


CHAPTERS = """;FFMETADATA1
[CHAPTER]
TIMEBASE=1/1000
START=0
END=3000
title=Opening
[CHAPTER]
TIMEBASE=1/1000
START=3000
END=6000
title=The End
"""


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_titles_from_chapters(ui, media, outdir, tmp_path):
    meta = tmp_path / "chapters.txt"
    meta.write_text(CHAPTERS, encoding="utf-8")
    video = str(tmp_path / "chaptered.mp4")
    ff.check(
        [
            *[ff.ffmpeg_path(), "-y", "-i", media["h264"], "-i", str(meta)],
            *["-map_metadata", "1", "-map_chapters", "1", "-c", "copy", video],
        ]
    )
    ui.reset()
    tab = ui.open("Animated Titles")
    _src(ui, tab, video)
    kept = tab.cards()  # the sample cards, put back afterwards
    for row in list(tab.rows):
        tab._remove(row)
    tab.from_chapters()
    assert [(c.line1, c.start) for c in tab.cards()] == [("Opening", 0.0), ("The End", 3.0)]
    out = str(outdir / "chapter_titles.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    for row in list(tab.rows):
        tab._remove(row)
    _ok(ui)
    ui.assert_media(out, video=True, min_duration=5.5)
    _src(ui, tab, media["h264"])  # no chapters: says so, adds nothing
    tab.from_chapters()
    assert not tab.rows and ui.dialogs.log
    for card in kept:
        tab.add_card(card)


# --- Frame Extractor: the sharpest frame nearby -----------------------------------

BLUR_LOG = """frame:0    pts:0       pts_time:0
lavfi.blur=4.80
frame:1    pts:512     pts_time:0.04
lavfi.blur=2.10
frame:2    pts:1024    pts_time:0.08
lavfi.blur=2.10
frame:3    pts:1536    pts_time:0.12
lavfi.blur=5.00
"""


def test_sharpest_time():
    from core.ops import frame_extractor as fe

    # the least blurred; of two equally sharp, the one nearer the moment asked for
    assert fe.sharpest_time(BLUR_LOG, 10.0, 10.1) == pytest.approx(10.08)
    assert fe.sharpest_time(BLUR_LOG, 10.0, 10.0) == pytest.approx(10.04)
    assert fe.sharpest_time("", 10.0, 10.0) is None
    assert fe.sharp_window(0.2, 30) == (0.0, 0.7)
    assert fe.sharp_window(10, 10.2) == (9.5, pytest.approx(0.7))
    cmd = fe.sharpness_cmd("in.mp4", 9.5, 1.0)
    assert any("blurdetect" in a for a in cmd)


def _grey_small(path, at=None):
    import subprocess

    pre = ["-ss", f"{at:.3f}"] if at is not None else []
    cmd = [ff.ffmpeg_path(), "-v", "error", *pre, "-i", path, "-frames:v", "1"]
    cmd += ["-vf", "scale=64:36,format=gray", "-f", "rawvideo", "-"]
    return subprocess.run(cmd, capture_output=True, check=True, timeout=60).stdout


def _diff(a, b):
    return sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_frame_extractor_sharpest_frame(ui, outdir, tmp_path):
    from core.ops import frame_extractor as fe

    clip = str(tmp_path / "blurry.mp4")  # 25 fps, blurred except the frame at 1.20 s
    blur = "gblur=sigma=10:enable='not(between(t,1.19,1.21))'"
    ff.check(
        [
            *[ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=3"],
            *["-vf", blur, "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", clip],
        ]
    )
    ui.reset()
    tab = ui.open("Frame Extractor")
    _src(ui, tab, clip)
    tab.mode_var.set("single")
    tab._mode_changed()
    tab.moment.set(1.0)
    tab.sharp_var.set(True)
    folder = outdir / "stills"
    tab.dir_var.set(str(folder))
    tab._render()
    ui.wait_idle(120)
    tab.sharp_var.set(False)
    _ok(ui)
    saved = [str(p) for p in folder.iterdir() if p.suffix == ".png"]
    assert len(saved) == 1 and not any(".part" in p for p in saved)
    got = _grey_small(saved[0])
    assert _diff(got, _grey_small(clip, 1.2)) < _diff(got, _grey_small(clip, 1.0)) / 2
    assert fe.SHARP_WINDOW == 0.5
