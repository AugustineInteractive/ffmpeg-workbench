"""Freeze Frame on the Qt window: freezes at several moments, with a flash."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core.i18n import t

pytestmark = [pytest.mark.qt]


def mean_rgb(path: str, at: float) -> tuple[int, ...]:
    res = subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-ss", str(at), "-i", path, "-frames:v", "1",
         "-vf", "scale=4:4:flags=area,format=rgb24", "-f", "rawvideo", "-"],
        capture_output=True, check=True, timeout=60,
    )  # fmt: skip
    return tuple(round(sum(res.stdout[c::3]) / 16) for c in range(3))


def test_the_page_shows_its_settings(qt):
    qt.open("freeze_frame")
    texts = qt.texts("freeze_frame")
    assert "Freeze Frame" in texts
    assert "White flash" in texts
    assert "Insert a freeze" in texts


@pytest.mark.ffmpeg
def test_a_freeze_past_the_end_is_explained(qt, media):
    page = qt.open("freeze_frame")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    page.at.var.set("99")
    page.render()
    assert "inside the clip" in qt.messages("warning")[-1]


@pytest.mark.ffmpeg
def test_the_moment_follows_the_playhead(qt, media):
    page = qt.open("freeze_frame")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    page.timeline.seek(2.5)
    assert ff.parse_time(page.at.var.get()) == pytest.approx(2.5)
    assert page.pos_var.get() == pytest.approx(2.5)


@pytest.mark.ffmpeg
def test_freeze_at_several_moments_with_a_flash(qt, media, tmp_path):
    page = qt.open("freeze_frame")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    page.mode_var.set("end")
    page.at.var.set("1")
    page.addMoment()
    assert page.mode_var.get() == "insert"  # several freezes are inserted ones
    page.at.var.set("3")
    page.addMoment()
    page.addMoment()  # the same moment twice counts once
    assert page.more_var.get() == "1, 3"
    assert "0:01" in page.momentsText
    page.hold_var.set("1")
    page.flash_var.set(True)
    out = str(tmp_path / "freezes.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.clearMoments()
    page.flash_var.set(False)
    page.hold_var.set("2")
    assert page.momentsText == t("freeze_frame.no_more_moments")
    assert not qt.messages("error"), qt.messages("error")
    dur = ff.duration_of(media["h264"])
    info = ff.probe(out, use_cache=False)
    assert info.require_video().duration == pytest.approx(dur + 2, abs=0.1)  # two 1 s holds
    assert info.require_audio().duration == pytest.approx(dur + 2, abs=0.1)
    assert min(mean_rgb(out, 1.0)) > 220  # the flash, as the picture stops
