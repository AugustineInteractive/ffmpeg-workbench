"""core/ops/intro_card.py: where a logo goes on a title card, and a real card with one."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core import proc
from core.ops import intro_card as ic

CARD = ic.Card(title="My Channel", subtitle="Subscribe")


def test_a_corner_logo_sits_a_margin_from_its_edges():
    w, h = 1920, 1080
    margin = round(1080 * 0.05)
    tl = ic.logo_spot(CARD, w, h, "logo.png", "top_left")
    tr = ic.logo_spot(CARD, w, h, "logo.png", "top_right")
    br = ic.logo_spot(CARD, w, h, "logo.png", "bottom_right")
    assert (tl.x, tl.y) == (str(margin), str(margin))
    assert (tr.x, tr.y) == (f"W-w-{margin}", str(margin))
    assert (br.x, br.y) == (f"W-w-{margin}", f"H-h-{margin}")
    assert tl.height == tr.height == br.height == 134  # an eighth of the height, even


@pytest.mark.parametrize("size", [(1920, 1080), (1080, 1920), (1280, 720)])
@pytest.mark.parametrize("position", ["centre", "lower"])
def test_a_logo_with_the_text_is_above_it_and_on_the_card(size, position):
    w, h = size
    card = ic.Card(title="My Channel", subtitle="Subscribe", position=position)
    logo = ic.logo_spot(card, w, h, "logo.png")
    top = int(logo.y)
    title_y = h * 0.70 if position == "lower" else h / 2
    assert top >= 0 and top + logo.height < title_y
    assert logo.height % 2 == 0 and logo.height >= min(w, h) * 0.19
    assert logo.x == ("(W-w)/2" if position == "centre" else f"{w * 0.07:.0f}")


def test_with_text_at_the_top_the_logo_goes_under_it():
    card = ic.Card(title="My Channel", subtitle="Subscribe", position="top")
    logo = ic.logo_spot(card, 1920, 1080, "logo.png")
    assert int(logo.y) > 1080 * 0.12 + 96  # below the title and the subtitle
    assert int(logo.y) + logo.height < 1080


def _look(logo: ic.Logo | None, music: str = "") -> ic.CardLook:
    return ic.CardLook(background=ic.Background("black"), fade=False, music=music, logo=logo)


def test_the_logo_is_an_input_and_the_sound_moves_after_it(tmp_path):
    logo = ic.Logo("logo.png", "10", "10", 100)
    cmd = ic.card_cmd(_look(logo), 640, 360, "30", 2.0, "card.ass", "out.mp4")
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert cmd[cmd.index("-loop") :][:8] == [
        "-loop",
        "1",
        "-framerate",
        "30",
        "-t",
        "2.000",
        "-i",
        "logo.png",
    ]
    assert "[1:v]scale=-2:100" in graph and "overlay=x=10:y=10" in graph
    assert cmd[cmd.index("[v]") + 2] == "2:a"  # silence is the third input

    music = tmp_path / "music.mp3"
    music.write_bytes(b"x")
    cmd = ic.card_cmd(_look(logo, str(music)), 640, 360, "30", 2.0, "card.ass", "out.mp4")
    assert "[2:a:0]atrim" in cmd[cmd.index("-filter_complex") + 1]

    plain = ic.card_cmd(_look(None), 640, 360, "30", 2.0, "card.ass", "out.mp4")
    assert "-loop" not in plain and "overlay" not in plain[plain.index("-filter_complex") + 1]
    assert "1:a" in plain


def _pixel(path: str, at: float, x: int, y: int) -> tuple[int, int, int]:
    """The colour of one pixel of the frame at *at* (RGB)."""
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-ss", str(at), "-i", path]
    vf = f"crop=1:1:{x}:{y},format=rgb24"
    r = ff.capture([*cmd, "-vf", vf, "-frames:v", "1", "-f", "rawvideo", "-"], text=False)
    assert r.returncode == 0 and len(r.stdout) == 3
    return r.stdout[0], r.stdout[1], r.stdout[2]


@pytest.mark.ffmpeg
def test_a_real_card_shows_the_logo_where_it_was_put(tmp_path, media):
    logo_png = str(tmp_path / "logo.png")
    make = [ff.ffmpeg_path(), "-hide_banner", "-y", "-f", "lavfi", "-i", "color=c=red:s=64x64"]
    assert proc.run([*make, "-frames:v", "1", logo_png], timeout=60).ok
    w, h = 640, 360
    logo = ic.logo_spot(CARD, w, h, logo_png, "top_left")
    script = ic.card_script(CARD, w, h, 1.5)
    subs = script.write(str(tmp_path / "card.ass"))
    out = str(tmp_path / "card.mp4")
    look = _look(logo, media["mp3"])
    assert proc.run(ic.card_cmd(look, w, h, "30", 1.5, subs, out), timeout=120).ok
    info = ff.probe(out, use_cache=False)
    assert info.has_audio and info.duration == pytest.approx(1.5, abs=0.1)
    margin = int(logo.x)
    r, g, b = _pixel(out, 1.2, margin + logo.height // 2, margin + logo.height // 2)
    assert r > 180 and g < 70 and b < 70  # the red logo, faded in
    r, g, b = _pixel(out, 1.2, w - 20, h - 20)
    assert max(r, g, b) < 30  # the black card elsewhere


@pytest.mark.ffmpeg
def test_the_preview_shows_the_logo_too(tmp_path):
    logo_png = str(tmp_path / "logo.png")
    make = [ff.ffmpeg_path(), "-hide_banner", "-y", "-f", "lavfi", "-i", "color=c=red:s=64x64"]
    assert proc.run([*make, "-frames:v", "1", logo_png], timeout=60).ok
    logo = ic.logo_spot(CARD, 1920, 1080, logo_png)
    subs = ic.card_script(CARD, 1920, 1080, 3.0).write(str(tmp_path / "card.ass"))
    cmd = ic.preview_cmd(_look(logo), 1920, 1080, "30", 3.0, subs, 1.8, (384, 216))
    r = ff.capture(cmd, text=False)
    assert r.returncode == 0 and r.stdout.startswith(b"\x89PNG")
