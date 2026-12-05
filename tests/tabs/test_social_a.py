"""Shortifier, Auto-Cropper, GIF Maker, Watermarker and Image Watermark."""

import os
import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import gif_maker, image_watermark, text_watermark
from core.ops import shortifier as shortifier_ops
from tabs.social import gif_maker as gif_page
from tabs.social import shortifier


def test_pure_helpers():
    assert text_watermark.parse_ranges("0-5, 1:00-1:10") == [(0.0, 5.0), (60.0, 70.0)]
    with pytest.raises(ValueError):
        text_watermark.parse_ranges("5-2")
    segs = text_watermark.bounce_path(10, 1920, 1080, 300, 60, 200)
    assert segs[-1][1] == pytest.approx(10, abs=0.01)
    assert all(-1 <= x <= 1920 - 300 + 1 for s in segs for x in (s[2], s[4]))
    g = shortifier_ops.reframe_graph(1080, 1920, "crop", "left")
    assert "x=(iw-ow)*0.0" in g
    assert "paletteuse=dither=bayer:bayer_scale=4" in gif_maker.gif_graph(15, 480, 128, "bayer4")
    assert "scale=192:-1" in image_watermark.logo_graph(
        1280, 720, image_watermark.Logo(pct=15, opacity=1, place="br")
    )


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


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("layout", ["crop", "blur", "mirror", "colour"])
def test_shortifier(ui, media, outdir, layout):
    ui.reset()
    tab = ui.open("The Shortifier")
    _src(ui, tab, media["h264"])
    tab.bg_var.set(shortifier.BACKGROUNDS[layout])
    out = str(outdir / f"short_{layout}.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    assert info.require_video().display_size == (1080, 1920) and info.has_audio


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("how,length", [("speed", 4.0), ("trim", 4.0), ("keep", 6.0)])
def test_shortifier_too_long(ui, media, outdir, monkeypatch, how, length):
    from core.ops import shortifier as ops

    monkeypatch.setitem(ops.PLATFORMS, "story", ops.Platform("Story", 1080, 1920, 4))  # a 4 s limit
    ui.reset()
    tab = ui.open("The Shortifier")
    _src(ui, tab, media["h264"])  # 6 s
    tab.platform_var.set(shortifier.platform_label("story"))
    tab.too_long_var.set(shortifier.TOO_LONG[how])
    out = str(outdir / f"short_{how}.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    tab.too_long_var.set(shortifier.TOO_LONG["trim"])
    tab.platform_var.set(shortifier.platform_label("shorts"))
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(length, abs=0.15) and info.has_audio
    assert info.require_audio().duration == pytest.approx(length, abs=0.15)  # sound kept in step


def test_fit_speed_is_capped():
    from core.ops import shortifier as ops

    assert ops.fit_speed(30, 60) == 1.0
    assert ops.fit_speed(90, 60) == pytest.approx(1.5, abs=0.01)
    assert ops.fit_speed(600, 60) == ops.MAX_SPEED_UP
    assert ops.faster_audio(3.0) == "atempo=2.0,atempo=1.50000"


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_auto_cropper(ui, media, outdir):
    boxed = str(outdir / "boxed.mp4")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-i",
            media["hevc10"],
            "-vf",
            "scale=960:540,pad=1280:720:160:90",
            "-c:v",
            "libx265",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p10le",
            "-c:a",
            "copy",
            boxed,
        ]
    )
    ui.reset()
    tab = ui.open("Auto-Cropper")
    _src(ui, tab, boxed)
    ui.wait_for(lambda: tab.box is not None, 60)
    assert tab.box == (160, 90, 960, 540)
    out = str(outdir / "nobars.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(120)
    _ok(ui)
    assert ff.probe(out, use_cache=False).require_video().display_size == (960, 540)


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize(
    "fmt,limit",
    [
        (gif_page.AnimFormat.GIF, ""),
        (gif_page.AnimFormat.GIF, "0.4"),
        (gif_page.AnimFormat.WEBP, ""),
    ],
)
def test_gif(ui, media, outdir, fmt, limit):
    ui.reset()
    tab = ui.open("Pro GIF Maker")
    _src(ui, tab, media["h264"])
    tab.format.value = fmt
    tab.limit_var.set(limit)
    tab.dur_var.set("2")
    ext = "." + fmt.value
    out = str(outdir / f"anim_{bool(limit)}{ext}")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _ok(ui)
    assert os.path.isfile(out)
    if limit:
        assert os.path.getsize(out) <= 0.4 * 1024 * 1024
    info = ff.probe(out, use_cache=False)
    assert info.require_video().codec.startswith("webp" if ext == ".webp" else "gif")


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_gif_boomerang_speed_and_caption(ui, media, outdir):
    ui.reset()
    tab = ui.open("Pro GIF Maker")
    _src(ui, tab, media["h264"])
    tab.format.value = gif_page.AnimFormat.GIF
    tab.limit_var.set("")
    tab.dur_var.set("2")
    tab.speed_var.set("2×")
    tab.boomerang_var.set(True)
    tab.caption_var.set("It's 100% {fine}")
    out = str(outdir / "meme.gif")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    tab.speed_var.set("1×")
    tab.boomerang_var.set(False)
    tab.caption_var.set("")
    _ok(ui)
    assert ff.probe(out, use_cache=False).duration == pytest.approx(2.0, abs=0.2)  # 2 s ÷ 2 × 2


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("place", ["br", "bounce", "jump"])
def test_text_watermark(ui, media, outdir, place):
    ui.reset()
    tab = ui.open("Watermarker")
    _src(ui, tab, media["vertical_noaudio"])
    tab.text_var.set("O'Brien {x} 50% \\o/")
    tab.place_var.set(text_watermark.PLACES[place])
    tab.always_var.set(place != "jump")
    tab.ranges_var.set("0-1.5")
    out = str(outdir / f"wm_{place}.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _ok(ui)
    ui.assert_media(out, video=True, min_duration=1.5)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_logo_watermark(ui, media, outdir, tmp_path):
    logo = str(tmp_path / "logo.png")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=red@0.5:s=300x120,format=rgba",
            "-frames:v",
            "1",
            logo,
        ]
    )
    ui.reset()
    tab = ui.open("Image Watermark")
    _src(ui, tab, media["h264"])
    tab.logo_row.set(logo)
    tab.window_var.set(True)
    tab.window.set(1, 3)
    out = str(outdir / "logo.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(ff.duration_of(media["h264"]), abs=0.1)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_logo_moves_by_keyframes(ui, media, outdir):
    from core import keyframes as kf

    logo = str(outdir / "kf_logo.png")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=300x120",
            "-frames:v",
            "1",
            logo,
        ]
    )
    ui.reset()
    tab = ui.open("Image Watermark")
    _src(ui, tab, media["h264"])
    tab.logo_row.set(logo)
    tab.window_var.set(False)  # shown all the time (an earlier test limits it)
    ui.pump(0.4)
    tab.motion.on_var.set(True)
    tab.motion._toggled()  # the first key: where the logo sits now
    assert len(tab.motion.key_list) == 1 and tab.motion.key_list[0].x > 50  # bottom right
    tab.motion.set_keys([kf.Key(0, 20, 20, 80, 0, 1.0), kf.Key(3, 80, 70, 150, 30, 0.6)])
    g = tab.graph(ff.probe(media["h264"]))
    assert "rotate=" in g and "eval=frame" in g
    out = str(outdir / "logo_kf.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    tab.motion.on_var.set(False)
    tab.motion._toggled()
    _ok(ui)

    def red_in(at: float, crop: str) -> float:
        head = [ff.ffmpeg_path(), "-v", "error", "-ss", str(at), "-i", out, "-frames:v", "1"]
        r = subprocess.run(
            [*head, "-vf", f"{crop},scale=8:8,format=rgb24", "-f", "rawvideo", "-"],
            capture_output=True,
            timeout=60,
        )
        px_ = r.stdout
        return sum(px_[i] - px_[i + 1] for i in range(0, len(px_), 3)) / (len(px_) / 3)

    # the logo starts top left and ends bottom right
    assert red_in(0.0, "crop=200:120:156:94") > red_in(0.0, "crop=200:120:924:454")
    assert red_in(4.5, "crop=200:120:924:454") > red_in(4.5, "crop=200:120:156:94")
