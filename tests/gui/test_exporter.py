"""Audio Converter on the Qt window."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import audio_export as ae
from gui.kit.widgets import ChoiceBox
from tests.test_audio_b_146 import levels

pytestmark = [pytest.mark.qt]


def _volume_peak(path):
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0"]
    r = subprocess.run(
        [*cmd, "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True
    )
    return float(r.stderr.split("max_volume:")[1].split("dB")[0])


def _convert(qt, src, fmt, out, **opts):
    """Convert with *opts* set, each by its place on the page (trim__start = trim.start);
    every one put back as it was afterwards."""
    page = qt.open("exporter")
    page.src_var.set(src)
    page.fmt.box.value = fmt
    undo = []
    for name, value in opts.items():
        target = page
        for part in name.split("__"):
            target = getattr(target, part)
        undo.append((target, target.value if isinstance(target, ChoiceBox) else target.get()))
        if isinstance(target, ChoiceBox):
            target.value = value
        else:
            target.set(value)
    page.out_var.set(out)
    try:
        page.render()
        qt.wait_idle()
    finally:
        for target, value in reversed(undo):
            if isinstance(target, ChoiceBox):
                target.value = value
            else:
                target.set(value)
        page.fmt.box.value = ae.AudioFormat.MP3
    assert not qt.messages("error") and not qt.messages("warning"), qt.messages()
    return ff.probe(out, use_cache=False)


def test_the_page_shows_its_sections(qt):
    qt.open("exporter")
    texts = qt.texts("exporter")
    assert "Audio Converter" in texts and "CBR (constant bitrate)" in texts
    assert "Export Audio" in texts


def test_the_format_decides_what_is_offered(qt):
    page = qt.open("exporter")
    page.fmt.box.value = ae.AudioFormat.FLAC
    try:
        assert not page.view.lossy and page.view.flac and "24-bit" in page.view.depths
        assert page.quality.comp.get() == ae.FORMAT_DEFS[ae.AudioFormat.FLAC].compression_default
    finally:
        page.fmt.box.value = ae.AudioFormat.MP3
    assert page.view.lossy and "320k" in page.view.bitrates


def test_old_recipes_still_load(qt):
    from gui.kit import capture

    page = qt.open("exporter")
    names = capture.variables(page)
    for old in ("fmt_box._text", "br_mode_var", "meta_vars[title]", "src_var", "out_var"):
        assert old in names


def test_speed_out_of_range_is_said(qt, media):
    page = qt.open("exporter")
    page.src_var.set(media["mp3"])
    page.effects.speed.set("10")
    try:
        page.render()
    finally:
        page.effects.speed.set("1")
    assert any("Speed" in m for m in qt.messages("warning")) and not page.job.busy


@pytest.mark.ffmpeg
def test_trim_is_start_to_end(qt, media, tmp_path):
    out = str(tmp_path / "trim.wav")
    info = _convert(qt, media["h264"], ae.AudioFormat.WAV, out, trim__start="1", trim__end="3")
    assert info.duration == pytest.approx(2.0, abs=0.05) and not info.has_video


@pytest.mark.ffmpeg
def test_24_bit_flac(qt, media, tmp_path):
    out = str(tmp_path / "deep.flac")
    _convert(qt, media["mp3"], ae.AudioFormat.FLAC, out, quality__depth="24-bit")
    cmd = [ff.ffprobe_path(), "-v", "error", "-select_streams", "a:0", "-show_entries"]
    cmd += ["stream=sample_fmt,bits_per_raw_sample", "-of", "csv=p=0", out]
    r = subprocess.run(cmd, capture_output=True, text=True, check=True)
    fmt_name, bits = r.stdout.strip().split(",")[:2]
    assert (fmt_name, int(bits)) == ("s32", 24)


@pytest.mark.ffmpeg
def test_peak_normalising(qt, media, tmp_path):
    out = str(tmp_path / "peak.wav")
    _convert(
        qt, media["mp3"], ae.AudioFormat.WAV, out, effects__norm=ae.Normalise.PEAK, effects__tp="-3"
    )
    assert _volume_peak(out) == pytest.approx(-3.0, abs=0.3)


@pytest.mark.ffmpeg
def test_speed_keeps_the_pitch(qt, media, tmp_path):
    out = str(tmp_path / "faster.wav")
    _convert(qt, media["mp3"], ae.AudioFormat.WAV, out, effects__speed="1.6", effects__fade_out="1")
    assert ff.probe(out, use_cache=False).duration == pytest.approx(5.0, abs=0.1)
    low = levels(out, 0.5, pre="pan=mono|c0=c0,bandpass=f=220:w=30,bandpass=f=220:w=30")
    sped = levels(out, 0.5, pre="pan=mono|c0=c0,bandpass=f=352:w=30,bandpass=f=352:w=30")
    assert low[3] > sped[3] + 20
