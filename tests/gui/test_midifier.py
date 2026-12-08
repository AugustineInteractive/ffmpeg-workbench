"""MIDIfier on the Qt window."""

from __future__ import annotations

import os
import subprocess
from types import SimpleNamespace

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_every_instrument(qt):
    page = qt.open("midifier")
    assert len(page.options.programs) == 128
    assert page.options.program.get() == "0 - Acoustic Grand Piano"
    assert "MIDIfier" in qt.texts("midifier")


def test_no_input_is_explained(qt):
    page = qt.open("midifier")
    page.src_var.set("")
    page.file_path = ""
    page.render()
    assert qt.messages("warning")


def test_melody_and_instrument_reach_the_job(qt, tmp_path, monkeypatch):
    from core import midi
    from gui.kit import common

    page = qt.open("midifier")
    jobs = []
    monkeypatch.setattr(common, "queue_job", lambda _page, job, **_kw: jobs.append(job))
    monkeypatch.setattr(page, "_player", lambda: ("fluidsynth", "font.sf2"))
    monkeypatch.setattr(page, "_audio_source", lambda _src: SimpleNamespace(duration=1.0))
    src = str(tmp_path / "tune.wav")
    open(src, "wb").close()
    page.src_var.set(src)
    page.out_var.set(str(tmp_path / "tune_midified.mp3"))
    page.options.melody.set(True)
    page.options.program.set(f"71 - {midi.GM_PROGRAMS[71]}")
    try:
        page.render()
    finally:
        page.options.melody.set(False)
        page.options.program.set("0 - Acoustic Grand Piano")
    settings = jobs[0].work.__self__.settings
    assert settings.melody is True and settings.program == 71


def test_a_bad_threshold_is_explained(qt, tmp_path, monkeypatch):
    page = qt.open("midifier")
    monkeypatch.setattr(page, "_player", lambda: ("fluidsynth", "font.sf2"))
    monkeypatch.setattr(page, "_audio_source", lambda _src: SimpleNamespace(duration=1.0))
    src = str(tmp_path / "tune.wav")
    open(src, "wb").close()
    page.src_var.set(src)
    page.options.note_thresh.set("2")
    try:
        page.render()
    finally:
        page.options.note_thresh.set("0.5")
    assert any("between" in m for m in qt.messages("warning"))


@pytest.mark.ffmpeg
def test_a_tune_is_midified(qt, tmp_path):
    from core import midi

    if not midi.find_fluidsynth() or not midi.find_soundfonts():
        pytest.skip("FluidSynth or a SoundFont is not available")
    src = str(tmp_path / "arp.wav")
    tone = "aevalsrc='0.5*sin(2*PI*if(lt(t,0.6),261.63,if(lt(t,1.2),329.63,392))*t)':d=1.8:s=44100"
    cmd = [ff.ffmpeg_path(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", tone, src]
    subprocess.run(cmd, check=True)
    page = qt.open("midifier")
    qt.wait_for(lambda: page._fs_path is not None and page._sf2_path is not None, 30)
    page.src_var.set(src)
    page.options.save_midi.set(True)
    out = str(tmp_path / "arp_midified.mp3")
    page.out_var.set(out)
    try:
        page.render()
        qt.wait_idle()
    finally:
        page.options.save_midi.set(False)
    assert not qt.messages("error") and not qt.messages("warning")
    info = ff.probe(out, use_cache=False)
    assert info.has_audio and info.duration == pytest.approx(2.8, abs=0.2)
    assert os.path.getsize(os.path.splitext(out)[0] + ".mid") > 30
