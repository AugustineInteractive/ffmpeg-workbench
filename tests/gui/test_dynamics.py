"""Audio Dynamics on the Qt window."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_every_stage(qt):
    qt.open("dynamics")
    texts = qt.texts("dynamics")
    assert "Audio Dynamics" in texts
    for stage in ("1. Noise Gate", "3. Compressor", "6. Limiter", "0. Rumble & hiss filter"):
        assert stage in texts
    assert "Makeup gain (dB)" in texts  # the colon Tk put after it is gone


def test_a_preset_sets_the_knobs_and_the_chain(qt):
    from gui.pages.audio.dynamics import VOICE_PRESETS

    page = qt.open("dynamics")
    flat, podcast = list(VOICE_PRESETS)[:2]
    page.preset_var.set(podcast)
    try:
        assert page.controls["comp_thresh"].get() == -18
        assert page.eq_gains[1].get() == -3
        assert "equalizer" in page.chain_note.get()
    finally:
        page.preset_var.set(flat)
        for var in page.eq_gains:
            var.set(0)


def test_no_file_is_explained(qt):
    page = qt.open("dynamics")
    page.src_var.set("")
    page.render()
    assert qt.messages("warning")


def test_old_recipes_name_the_files_as_before(qt):
    from gui.kit import capture

    page = qt.open("dynamics")
    names = capture.variables(page)
    assert "src_var" in names and "out_var" in names


@pytest.mark.ffmpeg
def test_the_default_chain(qt, media, tmp_path):
    page = qt.open("dynamics")
    page.src_var.set(media["h264"])
    out = str(tmp_path / "dyn.mp4")
    page.out_var.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.has_audio
    assert info.duration == pytest.approx(ff.duration_of(media["h264"]), abs=0.15)


def _mean_volume(path, start, seconds):
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-ss", str(start), "-t", str(seconds), "-i", path]
    cmd += ["-vn", "-af", "volumedetect", "-f", "null", "-"]
    log = subprocess.run(cmd, check=True, capture_output=True, text=True).stderr
    return float(log.split("mean_volume:")[1].split("dB")[0])


@pytest.mark.ffmpeg
def test_the_high_pass_cuts_rumble(qt, tmp_path):
    hum = str(tmp_path / "hum.wav")
    cmd = [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "sine=frequency=50:duration=4"]
    subprocess.run([*cmd, hum], check=True, capture_output=True)
    page = qt.open("dynamics")
    page.src_var.set(hum)
    assert not page.switches["cleanup_on"].get()
    page.switches["gate_on"].set(False)
    levels = []
    try:
        for on in (False, True):
            page.switches["cleanup_on"].set(on)
            page.controls["highpass"].set(200)
            out = str(tmp_path / f"hum_{on}.wav")
            page.out_var.set(out)
            page.render()
            qt.wait_idle()
            assert not qt.messages("error")
            levels.append(_mean_volume(out, 1.0, 2.0))
    finally:
        page.switches["gate_on"].set(True)
        page.switches["cleanup_on"].set(False)
        page.controls["highpass"].set(80)
    assert levels[1] < levels[0] - 18
