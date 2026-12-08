"""Loudness Normalizer and Audio Sync Shifter on the Qt window."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core import i18n
from core import loudness as ln
from core.ops import silence as sil

pytestmark = [pytest.mark.qt]


def _load(qt, page, path):
    page.src_row.set(path)
    page.src_row.flush()
    qt.pump(0.1)


def test_loudness_shows_its_settings(qt):
    qt.open("loudness")
    texts = qt.texts("loudness")
    assert "Loudness Normalizer" in texts and "Loudness (LUFS)" in texts


def test_loudness_target_fills_the_numbers(qt):
    page = qt.open("loudness")
    page.preset_var.set(page.targetChoices[2])  # EBU R128
    assert page.i_var.get() == "-23"
    page.preset_var.set(page.targetChoices[1])
    assert page.i_var.get() == "-16"


def test_loudness_bad_number_is_explained(qt, media):
    page = qt.open("loudness")
    _load(qt, page, media["wav_silence"])
    page.i_var.set("-200")
    try:
        page.render()
    finally:
        page.i_var.set("-16")
    assert any("between" in m for m in qt.messages("warning"))


@pytest.mark.ffmpeg
def test_loudness_two_pass(qt, media, tmp_path):
    page = qt.open("loudness")
    _load(qt, page, media["wav_silence"])
    out = str(tmp_path / "loud.wav")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    assert ln.measure(out, -16, -1.5, 11).input_i == pytest.approx(-16, abs=1.0)


@pytest.fixture(scope="module")
def two_tracks(media, tmp_path_factory):
    out = str(tmp_path_factory.mktemp("tracks") / "two_tracks.mkv")
    cmd = [ff.ffmpeg_path(), "-y", "-i", media["h264"], "-i", media["mp3"]]
    cmd += ["-map", "0:v", "-map", "0:a", "-map", "1:a", "-c", "copy", "-t", "6", out]
    subprocess.run(cmd, check=True, capture_output=True)
    return out


@pytest.mark.ffmpeg
def test_loudness_every_track(qt, two_tracks, tmp_path):
    page = qt.open("loudness")
    _load(qt, page, two_tracks)
    page.track_var.set(i18n.t("loudness.every_track"))
    page.analyse()
    qt.wait_for(lambda: not page.report.is_busy and bool(page.report.get()), 60)
    assert page.report.get().count("LUFS") == 2
    page.out_row.set(str(tmp_path / "both.wav"))
    page.render()
    assert qt.messages("warning")  # a WAV holds one track
    out = str(tmp_path / "both_loud.mkv")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and len(info.audio_streams) == 2


def test_sync_nudges_add_up(qt):
    page = qt.open("sync")
    page.offset_var.set("0.000")
    page.nudge(0.1)
    page.nudge(0.04)
    assert page.offset_var.get() == "0.140"
    page.offset_var.set("0.000")


def test_sync_bad_shift_is_explained(qt, media):
    page = qt.open("sync")
    _load(qt, page, media["h264"])
    page.offset_var.set("soon")
    try:
        page.render()
    finally:
        page.offset_var.set("0.000")
    assert qt.messages("warning")


def _beeps(path):
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-i", path, "-vn"]
    cmd += ["-af", "silencedetect=noise=-30dB:d=0.3", "-f", "null", "-"]
    log = subprocess.run(cmd, check=True, capture_output=True, text=True).stderr
    return [end for _start, end in sil.parse_silences(log, 99.0)][:-1]


@pytest.mark.ffmpeg
def test_sync_fixes_a_drift(qt, tmp_path):
    src = str(tmp_path / "drifting.mp4")
    beeps = "aevalsrc='0.5*sin(2*PI*1000*t)*between(mod(t\\,4)\\,1\\,1.15)':s=48000:d=10.2"
    cmd = [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:d=10"]
    cmd += ["-f", "lavfi", "-i", f"{beeps},atempo=0.990099", "-t", "10"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", src]
    subprocess.run(cmd, check=True, capture_output=True)
    page = qt.open("sync")
    _load(qt, page, src)
    page.drift_var.set("0.1")
    out = str(tmp_path / "in_sync.mp4")
    page.out_row.set(out)
    try:
        page.render()
        qt.wait_idle()
    finally:
        page.drift_var.set("0")
    assert not qt.messages("error")
    after = _beeps(out)
    assert after[2] - after[0] == pytest.approx(8.0, abs=0.01)
    assert ff.probe(out, use_cache=False).duration == pytest.approx(10, abs=0.1)
