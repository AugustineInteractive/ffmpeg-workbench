"""Speed Ramper on the Qt window: constant speeds, ramps, "make it last"."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core.ops import speed_ramp as sr_ops
from gui.pages.visuals.speed_ramp import page as speed_ramp

pytestmark = [pytest.mark.qt]


def _reset(page) -> None:
    page.mode_var.set("constant")
    page.speed_var.set(2.0)
    page.audio_var.set(speed_ramp.AUDIO["tempo"])
    page.preset_var.set("")


def test_the_page_shows_its_settings(qt):
    page = qt.open("speed_ramp")
    texts = qt.texts("speed_ramp")
    assert "Constant speed" in texts and "Speed ramp (smooth curve)" in texts
    assert len(page.points) == 5  # "Speed up in the middle" to start with


def test_points_are_added_edited_and_removed(qt):
    page = qt.open("speed_ramp")
    page.mode_var.set("ramp")
    n = len(page.points)
    page.addPoint()
    assert len(page.points) == n + 1
    page.editPoint(n, "oops", "1")
    with pytest.raises(ValueError, match="is not a time"):
        page.parsed_points()
    page.removePoint(n)
    assert len(page.parsed_points()) == n
    assert speed_ramp.AUDIO["pitch"] not in page.audioChoices  # a ramp keeps the pitch or mutes
    _reset(page)


def test_a_bad_point_is_explained(qt, media):
    page = qt.open("speed_ramp")
    page.src_row.set(media["h264"])
    page.mode_var.set("ramp")
    page.preset_var.set("Ramp up (1× → 4×)")
    page.presetChosen()
    page.editPoint(1, "1", "99")
    page.render()
    assert any("Point 2 speed" in m for m in qt.messages("warning"))
    _reset(page)


@pytest.mark.ffmpeg
@pytest.mark.parametrize("mode", ["double", "half_pitch", "ramp"])
def test_speed(qt, media, tmp_path, mode):
    page = qt.open("speed_ramp")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    src_dur = ff.duration_of(media["h264"])
    if mode == "ramp":
        page.mode_var.set("ramp")
        page.preset_var.set("Speed up in the middle")
        page.presetChosen()
        expected = sr_ops.output_duration(sr_ops.normalise_points(page.parsed_points(), src_dur))
    else:
        page.mode_var.set("constant")
        speed = 2.0 if mode == "double" else 0.5
        page.speed_var.set(speed)
        if mode == "half_pitch":
            page.audio_var.set(speed_ramp.AUDIO["pitch"])
        expected = src_dur / speed
    out = str(tmp_path / f"speed_{mode}.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error") and not qt.messages("warning")
    info = ff.probe(out, use_cache=False)
    assert info.require_video().duration == pytest.approx(expected, abs=0.12)
    assert info.require_audio().duration == pytest.approx(expected, abs=0.15)
    _reset(page)


@pytest.mark.ffmpeg
@pytest.mark.parametrize("mode", ["constant", "ramp"])
def test_speed_ramper_makes_it_last_exactly(qt, media, tmp_path, mode):
    page = qt.open("speed_ramp")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    page.mode_var.set(mode)
    if mode == "ramp":
        page.preset_var.set("Slow-mo in the middle")
        page.presetChosen()
    page.fit.length_var.set("nonsense")
    assert not page.fit.fit() and qt.messages("warning")
    qt.reset()
    page.fit.length_var.set("0.05")  # would need far more than 16x
    assert not page.fit.fit() and qt.messages("warning")
    qt.reset()
    page.fit.length_var.set("2.5")
    assert page.fit.fit()
    if mode == "ramp":
        pts = sr_ops.normalise_points(page.parsed_points(), page.duration)
        assert sr_ops.output_duration(pts) == pytest.approx(2.5, abs=1e-3)
    else:
        assert page.speed_var.get() == pytest.approx(page.duration / 2.5)
    out = str(tmp_path / f"fit_{mode}.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.require_video().duration == pytest.approx(2.5, abs=0.12)
    page.fit.length_var.set("")
    _reset(page)
