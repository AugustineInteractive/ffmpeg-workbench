"""Voice Isolation on the Qt window."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("voice_isolation")
    texts = qt.texts("voice_isolation")
    assert "Voice Isolation" in texts
    assert "Neural network (RNNoise) - recommended" in texts


def test_a_custom_model_must_be_chosen(qt, media):
    page = qt.open("voice_isolation")
    page.src_row.set(media["wav_silence"])
    page.model_var.set(page.customChoice)
    try:
        page.render()
    finally:
        page.model_var.set(page.modelChoices[0])
    assert any(".rnnn" in m for m in qt.messages("warning"))


@pytest.mark.ffmpeg
@pytest.mark.parametrize("method", ["neural", "fft"])
def test_the_voice_is_cleaned(qt, media, tmp_path, method):
    page = qt.open("voice_isolation")
    page.src_row.set(media["wav_silence"])
    page.method_var.set(method)
    out = str(tmp_path / f"clean_{method}.wav")
    page.out_row.set(out)
    try:
        page.render()
        qt.wait_idle()
    finally:
        page.method_var.set("neural")
    assert not qt.messages("error") and not qt.messages("warning")
    info = ff.probe(out, use_cache=False)
    assert info.has_audio and not info.has_video
    assert info.duration == pytest.approx(ff.duration_of(media["wav_silence"]), abs=0.1)


def test_hear_what_is_removed(qt, tmp_path, monkeypatch):
    from gui.kit import listen

    noisy = str(tmp_path / "noisy.wav")
    cmd = [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1"]
    subprocess.run([*cmd, noisy], check=True, capture_output=True)
    heard = []
    monkeypatch.setattr(listen, "preview_audio", lambda src, af, **_kw: heard.append((src, af)))
    page = qt.open("voice_isolation")
    page.src_row.set(noisy)
    page.method_var.set("fft")
    try:
        page.previewRemoved()
    finally:
        page.method_var.set("neural")
    ((src, af),) = heard
    assert src == noisy and af.endswith(":om=n") and "highpass" not in af
