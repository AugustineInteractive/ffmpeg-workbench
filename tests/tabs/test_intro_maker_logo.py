"""Intro/Outro Maker: a logo on the card, in the preview and in the video made."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core import proc
from tabs.social import intro_maker

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]


def _pixel(path: str, at: float, x: int, y: int) -> tuple[int, int, int]:
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-ss", str(at), "-i", path]
    vf = f"crop=1:1:{x}:{y},format=rgb24"
    r = ff.capture([*cmd, "-vf", vf, "-frames:v", "1", "-f", "rawvideo", "-"], text=False)
    assert r.returncode == 0 and len(r.stdout) == 3
    return r.stdout[0], r.stdout[1], r.stdout[2]


def test_a_logo_in_the_corner_of_an_intro(ui, media, outdir, tmp_path):
    logo = str(tmp_path / "logo.png")
    make = [ff.ffmpeg_path(), "-hide_banner", "-y", "-f", "lavfi", "-i", "color=c=red:s=80x80"]
    assert proc.run([*make, "-frames:v", "1", logo], timeout=60).ok
    ui.reset()
    tab = ui.open("Intro/Outro Maker")
    tab.card.bg_var.set(intro_maker.BACKGROUNDS["black"])
    tab.card.bg_changed()
    tab.card.dur_var.set("2")
    tab.card.fade_var.set(False)
    tab.card.logo_row.set(logo)
    tab.card.logo_place_var.set(intro_maker.LOGO_PLACES["bottom_right"])
    tab.attach_var.set(intro_maker.ATTACH["before"])
    tab.main_row.set(media["h264"])
    out = str(outdir / "intro_logo.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(300)
    assert not ui.dialogs.errors() and not ui.dialogs.warnings()
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(ff.duration_of(media["h264"]) + 2.0, abs=0.25)
    w, h = 1280, 720  # made at the video's size
    margin = round(720 * 0.05)
    r, g, b = _pixel(out, 1.5, w - margin - 30, h - margin - 30)
    assert r > 180 and g < 70 and b < 70  # the red logo
    r, g, b = _pixel(out, 1.5, 30, h - margin - 30)
    assert max(r, g, b) < 30  # black where there's no logo
