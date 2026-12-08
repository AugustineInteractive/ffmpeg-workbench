"""Denoise and Deinterlace on the Qt window: their settings, the clean-ups and the
field check, and real renders."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _settle(qt) -> None:
    """The previews the last changes asked for, made (none left running at the end)."""
    qt.pump(0.5)
    qt.wait_idle()


def test_denoise_shows_its_settings(qt):
    qt.open("denoise")
    texts = qt.texts("denoise")
    assert "Fast - spatial + temporal (hqdn3d)" in texts
    assert "Very strong" in texts and "DENOISE" in " ".join(texts).upper()


def test_denoise_says_when_best_quality_is_slow(qt):
    from gui.pages.visuals.denoise import METHODS

    page = qt.open("denoise")
    page.method_var.set(METHODS["nlm"])
    assert page.gpuNote
    page.method_var.set(METHODS["fast"])
    assert page.gpuNote == ""


def test_nothing_chosen_says_so(qt):
    for key in ("denoise", "deinterlace"):
        page = qt.open(key)
        page.src_row.set("")
        qt.reset()
        page.render()
        assert qt.messages("warning"), key


@pytest.mark.ffmpeg
def test_denoised_with_the_cleanups(qt, media, tmp_path):
    from core.ops import denoise as dn

    page = qt.open("denoise")
    page.load_file(media["h264"])
    page.deblock_var.set(True)
    page.deband_var.set(True)
    chain = page._chain("hqdn3d")
    assert chain.startswith(dn.DEBLOCK) and chain.endswith(dn.DEBAND)
    page.preset(7.5)
    assert page.strength_var.get() == 7.5
    out = tmp_path / "dn.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.deblock_var.set(False)
    page.deband_var.set(False)
    _settle(qt)
    assert not qt.messages("error")
    assert ff.probe(str(out), use_cache=False).duration == pytest.approx(
        ff.duration_of(media["h264"]), abs=0.15
    )


def _interlaced(path: str, order: str = "tff", interlace: int = 4) -> str:
    subprocess.run(
        [ff.ffmpeg_path(), "-y", "-v", "error", "-f", "lavfi", "-i",
         f"testsrc2=s=720x576:r=50:d=4,tinterlace={interlace},setfield={order}",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", path],
        check=True,
    )  # fmt: skip
    return path


@pytest.mark.ffmpeg
def test_the_check_sets_the_mode(qt, tmp_path):
    from core.i18n import t
    from gui.pages.visuals.deinterlace import MODES, ORDERS

    src = _interlaced(str(tmp_path / "bff.mp4"), "bff", 5)
    page = qt.open("deinterlace")
    page.load_file(src)
    qt.wait_for(lambda: page._info is not None, 10)
    assert "720" in page.infoText
    page.mode_var.set(MODES["all"])
    page.check_fields()
    assert page.checking
    qt.wait_for(lambda: not page.checking, 60)
    assert page.checkText == t("deinterlace.scan.interlaced_bff", n=100)
    assert page.mode_var.get() == MODES["smart"] and page.order_var.get() == ORDERS["bff"]
    page.order_var.set(ORDERS["auto"])


@pytest.mark.ffmpeg
def test_deinterlaced_at_double_rate(qt, tmp_path):
    from gui.pages.visuals.deinterlace import MODES

    src = _interlaced(str(tmp_path / "tff.mp4"))
    page = qt.open("deinterlace")
    page.load_file(src)
    page.mode_var.set(MODES["double"])
    out = tmp_path / "prog.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.mode_var.set(MODES["smart"])
    _settle(qt)
    assert not qt.messages("error")
    v = ff.probe(str(out), use_cache=False).require_video()
    assert v.fps == pytest.approx(50, abs=0.1) and v.field_order in ("progressive", "")
