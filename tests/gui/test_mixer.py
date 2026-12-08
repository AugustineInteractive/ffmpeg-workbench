"""Audio Mixer on the Qt window."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_tracks(qt):
    page = qt.open("mixer")
    texts = qt.texts("mixer")
    assert "Audio Mixer" in texts and "T1" in texts and "Narration / Voice" in texts
    assert len(page.trackList) == len(page.tracks)


def test_tracks_are_added_up_to_eight(qt):
    page = qt.open("mixer")
    start = len(page.tracks)
    while len(page.tracks) < 8:
        page.addTrack()
    page.addTrack()
    assert len(page.tracks) == 8 and qt.messages("info")
    while len(page.tracks) > start:
        page.removeLastTrack()


def test_nothing_to_mix_is_explained(qt, media):
    page = qt.open("mixer")
    page.vid_var.set(media["h264"])
    for trk in page.tracks:
        trk.path_var.set("")
    page.keep_vid_audio_var.set(False)
    page.render()
    assert any("Add audio tracks" in m for m in qt.messages("warning"))


def test_a_dropped_sound_becomes_a_track(qt, media):
    page = qt.open("mixer")
    n = len(page.tracks)
    assert page.load_file(media["mp3"])
    assert len(page.tracks) == n + 1 and page.tracks[-1].path_var.get() == media["mp3"]
    page.removeLastTrack()


@pytest.mark.ffmpeg
@pytest.mark.parametrize("fmt", ["aac256", "wav"])
def test_two_tracks_mixed(qt, media, tmp_path, fmt):
    from gui.pages.audio.mixer.track import AUDIO_ONLY, MixOutput

    page = qt.open("mixer")
    page.vid_var.set(media["h264"])
    a, b = page.tracks[:2]
    a.path_var.set(media["mp3"])
    a.offset_var.set("1.5")
    a.fadein_var.set("0.5")
    a.pan_var.set(-0.5)
    b.path_var.set(media["wav_silence"])
    b.loop_var.set(True)
    for extra in page.tracks[2:]:
        extra.enabled.set(False)
    page.out_fmt.value = MixOutput(fmt)
    out = str(tmp_path / ("mix.wav" if MixOutput(fmt) in AUDIO_ONLY else "mix.mp4"))
    page.out_var.set(out)
    try:
        page.render()
        qt.wait_idle()
    finally:
        page.out_fmt.value = MixOutput.AAC_256
        for trk in page.tracks:
            trk.enabled.set(True)
    assert not qt.messages("error") and not qt.messages("warning")
    info = ff.probe(out, use_cache=False)
    assert info.has_audio and info.require_audio().channels == 2
    assert info.has_video == (fmt == "aac256")
    assert info.duration == pytest.approx(ff.duration_of(media["h264"]), abs=0.15)


@pytest.fixture(scope="module")
def talk(media, tmp_path_factory):
    """6 s of picture with sound, silent from 2 s to 4 s."""
    out = str(tmp_path_factory.mktemp("talk") / "talk.mp4")
    cmd = [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30"]
    cmd += ["-i", media["wav_silence"], "-t", "6", "-c:v", "libx264", "-pix_fmt", "yuv420p"]
    subprocess.run([*cmd, "-c:a", "aac", "-shortest", out], check=True, capture_output=True)
    return out


def _band_volume(path, hz, start, seconds):
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-ss", str(start), "-t", str(seconds), "-i", path]
    cmd += ["-af", f"bandpass=f={hz}:width_type=q:w=8,volumedetect", "-f", "null", "-"]
    log = subprocess.run(cmd, check=True, capture_output=True, text=True).stderr
    return float(log.split("mean_volume:")[1].split("dB")[0])


@pytest.mark.ffmpeg
def test_the_music_ducks_under_the_voice(qt, media, talk, tmp_path):
    from gui.pages.audio.mixer.track import TRACK_TYPES, MixOutput

    page = qt.open("mixer")
    page.vid_var.set(talk)
    page.keep_vid_audio_var.set(True)
    page.vid_audio_vol_var.set(2.0)
    page.normalize_var.set(False)
    music = page.tracks[0]
    music.path_var.set(media["mp3"])
    music.type_var.set(TRACK_TYPES[1])
    music.offset_var.set("0")  # (as a new page has them)
    music.fadein_var.set("0")
    music.pan_var.set(0.0)
    for extra in page.tracks[1:]:
        extra.enabled.set(False)
    page.out_fmt.value = MixOutput.WAV
    dips = []
    try:
        for duck in (False, True):
            page.duck_var.set(duck)
            out = str(tmp_path / f"mix_{duck}.wav")
            page.out_var.set(out)
            page.render()
            qt.wait_idle()
            assert not qt.messages("error")
            dips.append(_band_volume(out, 220, 0.7, 1.0) - _band_volume(out, 220, 2.6, 1.0))
    finally:
        page.duck_var.set(False)
        page.keep_vid_audio_var.set(False)
        page.normalize_var.set(True)
        page.out_fmt.value = MixOutput.AAC_256
    assert dips[0] == pytest.approx(0, abs=1.0)
    assert dips[1] < -6
