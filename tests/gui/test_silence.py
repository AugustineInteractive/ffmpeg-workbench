"""Silence Remover on the Qt window: pauses cut out, or sped up."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import silence as sil

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("silence")
    texts = qt.texts("silence")
    assert "Silence Remover" in texts
    assert "Shortest pause (s)" in texts
    assert "ANALYSE" in texts


def test_a_bad_threshold_is_explained(qt, media):
    page = qt.open("silence")
    page.src_row.set(media["wav_silence"])
    page.thr_var.set("loud")
    try:
        page.render()
    finally:
        page.thr_var.set("-35")
    assert any("must be a number" in m for m in qt.messages("warning"))
    assert not page.job.busy


def test_nothing_chosen_says_so(qt):
    page = qt.open("silence")
    page.src_row.set("")
    page.analyse()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_analyse_reports_what_would_go(qt, media):
    page = qt.open("silence")
    page.src_row.set(media["wav_silence"])
    page.analyse()
    qt.wait_for(lambda: not page.report.is_busy and bool(page.report.get()), 30)
    assert "0:0" in page.report.get()


@pytest.mark.ffmpeg
def test_the_pauses_are_cut(qt, media, tmp_path):
    page = qt.open("silence")
    page.src_row.set(media["wav_silence"])
    out = tmp_path / "tight.wav"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    assert ff.duration_of(str(out)) < ff.duration_of(media["wav_silence"]) - 0.5


@pytest.fixture(scope="module")
def talk(media, tmp_path_factory):
    """6 s of picture with sound, silent from 2 s to 4 s."""
    out = str(tmp_path_factory.mktemp("talk") / "talk.mp4")
    cmd = [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30"]
    cmd += ["-i", media["wav_silence"], "-t", "6", "-c:v", "libx264", "-pix_fmt", "yuv420p"]
    subprocess.run([*cmd, "-c:a", "aac", "-shortest", out], check=True, capture_output=True)
    return out


@pytest.mark.ffmpeg
def test_the_pauses_are_sped_up(qt, talk, tmp_path):
    page = qt.open("silence")
    page.src_row.set(talk)
    page.pauses.value = sil.Pauses.X4
    page.encoder.set_codec("h264")
    page.encoder._hw_var.set(page.encoder._hw_choices[1][1])  # software: same on every machine
    out = tmp_path / "sped.mp4"
    page.out_row.set(str(out))
    try:
        page.render()
        qt.wait_idle()
    finally:
        page.pauses.value = sil.Pauses.CUT
    assert not qt.messages("error"), qt.messages("error")
    info = ff.probe(str(out), use_cache=False)
    assert info.duration == pytest.approx(2.15 + 2.15 + 1.7 / 4, abs=0.12)
    assert info.require_video().fps == pytest.approx(30, abs=0.5)
