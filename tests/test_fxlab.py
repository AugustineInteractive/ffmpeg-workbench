"""Special Effects' Stylize and Distort & time pages (core/ops/fxlab.py,
tabs/visuals/fxlab.py): every effect renders, keeps the size and the length,
and can go on just part of the video, fading in and out."""

from __future__ import annotations

import os
import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import fxlab as fl

pytestmark = pytest.mark.ffmpeg


def _render(media, vf: str, out: str) -> ff.MediaInfo:
    src = media["h264"]
    head = [ff.ffmpeg_path(), "-y", "-v", "error", "-t", "1.5", "-i", src, "-vf", vf, "-an"]
    r = subprocess.run(
        [*head, "-c:v", "libx264", "-preset", "ultrafast", out],
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert r.returncode == 0, r.stderr[-800:]
    return ff.probe(out, use_cache=False)


@pytest.mark.parametrize("effect", fl.EFFECTS, ids=lambda e: e.id)
def test_every_effect_renders_at_the_same_size(media, tmp_path, effect):
    info = ff.probe(media["h264"])
    w, h = info.require_video().display_size
    whole = _render(media, fl.chain(effect, {}, w, h), str(tmp_path / "whole.mp4"))
    assert (whole.width, whole.height) == (w, h)
    assert whole.duration == pytest.approx(1.5, abs=0.1)
    part = fl.chain(effect, {}, w, h, fl.Window(0.4, 1.0, 0.2))
    assert _render(media, part, str(tmp_path / "part.mp4")).duration == pytest.approx(1.5, abs=0.1)


def _variants():
    """Every choice of every effect's drop-downs, with the rest at their defaults."""
    for e in fl.EFFECTS:
        for p in e.params:
            for c in p.choices:
                if c != p.default:
                    yield pytest.param(e, {p.key: c}, id=f"{e.id}-{c}")
    yield pytest.param(fl.BY_ID["kaleidoscope"], {"pulse": 1, "cycle": 2, "cx": 20}, id="k-all")
    yield pytest.param(fl.BY_ID["neon"], {"tint": "one", "colour": "#ff00aa"}, id="neon-pink")


@pytest.mark.parametrize("effect,values", list(_variants()))
def test_every_choice_renders(media, tmp_path, effect, values):
    info = ff.probe(media["h264"])
    w, h = info.require_video().display_size
    out = _render(media, fl.chain(effect, values, w, h, mix=0.7), str(tmp_path / "v.mp4"))
    assert (out.width, out.height) == (w, h)


def test_settings_stay_inside_their_range_and_choices_are_used():
    k = fl.BY_ID["kaleidoscope"]
    assert "geq" in k.filter({"segments": 999}, 640, 360)  # clamped, not refused
    assert (
        fl.BY_ID["film"]
        .filter({"look": "cross_process"}, 640, 360)
        .startswith("curves=preset=cross_process")
    )
    assert "#" not in fl.BY_ID["duotone"].filter({"shadows": "#000000"}, 640, 360)
    with pytest.raises(ValueError):
        fl.chain(k, {}, 640, 360, fl.Window(5, 2))


def test_only_part_of_the_video_is_changed(media, tmp_path):
    """Negative between 0.5 s and 1 s: frames outside keep their colours."""
    info = ff.probe(media["h264"])
    w, h = info.require_video().display_size
    out = str(tmp_path / "neg.mp4")
    _render(media, fl.chain(fl.BY_ID["negative"], {}, w, h, fl.Window(0.5, 1.0)), out)

    def pixels(path: str, at: float) -> bytes:
        grab = [ff.ffmpeg_path(), "-v", "error", "-ss", str(at), "-i", path, "-frames:v", "1"]
        r = subprocess.run(
            [*grab, "-vf", "scale=64:36,format=gray", "-f", "rawvideo", "-"],
            capture_output=True,
            timeout=60,
        )
        return r.stdout

    for at, changed in ((0.2, False), (0.75, True), (1.3, False)):
        a, b = pixels(media["h264"], at), pixels(out, at)
        diff = sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a)
        assert (diff > 20) is changed, (at, diff)


@pytest.mark.gui
def test_the_page_previews_and_renders_part_of_a_video(ui, media, outdir):
    tab = ui.open("Special Effects")
    lab = tab.labs["distort"]
    lab.master.select(lab)
    lab.load(media["h264"])
    lab.choose("kaleidoscope")
    lab.set_value("segments", 8)
    assert lab.values()["segments"] == 8
    assert "geq" in lab.preview_chain()
    lab.whole_var.set(False)
    lab.from_var.set("0.5")
    lab.to_var.set("1.5")
    lab.fade_var.set("0.25")
    out = str(outdir / "kaleido.mp4")
    lab.out_row.set(out)
    lab.render()
    ui.wait_idle(240)
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    info = ff.probe(out, use_cache=False)
    src = ff.probe(media["h264"])
    assert info.duration == pytest.approx(src.duration, abs=0.2) and info.has_audio
    assert os.path.getsize(out) > 0


@pytest.mark.gui
def test_a_dropped_video_reaches_the_effect_pages(ui, media):
    tab = ui.open("Special Effects")
    assert tab.load_file(media["h264"])
    ui.pump(0.5)
    assert all(lab.src_var.get() == media["h264"] for lab in tab.labs.values())
    stylize = tab.labs["stylize"]
    stylize.choose("duotone")
    stylize.set_value("shadows", "#102030")
    assert stylize.values()["shadows"] == "#102030"


def test_every_effect_is_listed_named_and_explained():
    from tabs.kit import effect_lab as page

    listed = [(g, e) for g, _sec, ids in page.SECTIONS for e in ids]
    assert sorted(e for _g, e in listed) == sorted(fl.BY_ID)  # each once
    assert all(fl.BY_ID[e].group == g for g, e in listed)
    assert set(fl.BY_ID) <= set(page.NAMES.english) & set(page.BLURBS.english)
    assert {p.key for e in fl.EFFECTS for p in e.params} <= set(page.PARAMS.english)
    assert {c for e in fl.EFFECTS for p in e.params for c in p.choices} <= set(page.CHOICES.english)
    assert len(fl.EFFECTS) >= 54


@pytest.mark.gui
def test_live_preview_plays_the_effect_and_stops(ui, media):
    tab = ui.open("Special Effects")
    lab = tab.labs["stylize"]
    lab.master.select(lab)
    lab.load(media["h264"])
    lab.choose("negative")
    ui.pump(1.0)
    view = lab.compare.view_after
    drawn: list[int] = []
    view.after_draw = lambda: drawn.append(1)
    lab.compare.play()
    ui.wait_for(lambda: len(drawn) > 10, 30)  # moving frames, not one still
    assert lab.compare.playing and "Stop" in lab.compare.play_btn.cget("text")
    lab.compare.stop()
    assert not lab.compare.playing
    ui.pump(0.5)
    settled = len(drawn)
    ui.pump(1.0)
    assert len(drawn) == settled  # nothing streams any more
    view.after_draw = None


@pytest.mark.parametrize("blend", fl.BLENDS)
def test_every_blend_mode_renders(media, tmp_path, blend):
    vf = fl.chain(fl.BY_ID["glow"], {}, 1280, 720, blend=blend, mix=0.8)
    assert _render(media, vf, str(tmp_path / "b.mp4")).width == 1280


def test_a_shape_keeps_the_effect_inside_it(media, tmp_path):
    """Negative inside a hard-edged rectangle in the middle: the corner keeps
    its colours, the centre changes."""
    shape = fl.Shape("rectangle", 50, 50, 40, 40, feather=0.1)
    out = str(tmp_path / "shape.mp4")
    _render(media, fl.chain(fl.BY_ID["negative"], {}, 1280, 720, shape=shape), out)

    def grab(path: str, crop: str) -> bytes:
        head = [ff.ffmpeg_path(), "-v", "error", "-ss", "0.5", "-i", path, "-frames:v", "1"]
        r = subprocess.run(
            [*head, "-vf", f"{crop},scale=16:16,format=gray", "-f", "rawvideo", "-"],
            capture_output=True,
            timeout=60,
        )
        return r.stdout

    def diff(crop: str) -> float:
        a, b = grab(media["h264"], crop), grab(out, crop)
        return sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a)

    assert diff("crop=200:200:0:0") < 8  # a corner: outside the shape
    assert diff("crop=200:200:540:260") > 20  # the middle: inside
    inverted = fl.Shape("ellipse", 50, 50, 40, 40, 10, invert=True).mask()
    assert inverted.startswith("255*(1-")
