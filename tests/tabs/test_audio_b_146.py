"""1.4.6 additions to the audio tools, part 2 (the pages): Voice Changer, ..."""

from __future__ import annotations

import shutil

import pytest

from core import ffmpeg as ff
from core.i18n import t
from tests.test_audio_b_146 import levels


@pytest.fixture(scope="module")
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


def _ok(ui):
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert not ui.dialogs.warnings(), ui.dialogs.warnings()


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_voice_changer_only_between(ui, media, outdir):
    from tabs.audio.voice_changer import PRESET_LABELS

    ui.reset()
    tab = ui.open("Voice Changer")
    tab.src_var.set(media["mp3"])  # 220 + 330 Hz: the telephone's band cuts both
    ui.pump(0.6)
    tab.preset_var.set(PRESET_LABELS["phone"])
    tab.span_on.set(True)
    tab.span.set(2.0, 4.0)
    out = str(outdir / "voice_span.wav")
    tab.out_row.set(out)
    try:
        tab._render()
        ui.wait_idle(120)
    finally:  # the page is shared with the other tests
        tab.span_on.set(False)
        tab.preset_var.set(PRESET_LABELS["chipmunk"])
    _ok(ui)
    assert ff.probe(out, use_cache=False).duration == pytest.approx(8.0, abs=0.1)
    lv = levels(out, 0.5)
    untouched = lv[0:4] + lv[9:16]
    assert max(untouched) - min(untouched) < 1.0  # the real voice either side
    assert all(v < lv[0] - 5 for v in lv[5:8])  # the telephone between 2 and 4 s


@pytest.mark.gui
def test_voice_changer_span_must_make_sense(ui, media):
    ui.reset()
    tab = ui.open("Voice Changer")
    tab.src_var.set(media["mp3"])
    ui.pump(0.6)
    tab.span_on.set(True)
    tab.span.set(5.0, 3.0)
    try:
        tab._render()
        ui.pump(0.2)
    finally:
        tab.span_on.set(False)
    assert ui.dialogs.warnings()
    assert not ui.ffmpeg_commands()


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_laugh_track_only_between(ui, media, outdir):
    ui.reset()
    tab = ui.open("Laugh Track Remover")
    c = tab._classic
    tab._src_var.set(media["h264"])  # 6 s of 440 Hz
    tab._engine_var.set("ffmpeg")
    tab._export_mode.set("audio")
    c.profile.use.set(False)
    c.eq.use.set(True)  # a deep dip right where the tone is
    c.eq_low.set("300")
    c.eq_high.set("600")
    c.eq_depth.set(24)
    c.span_on.set(True)
    c.span.set(2.0, 4.0)
    out = str(outdir / "laughs_span.wav")
    tab._out_var.set(out)
    try:
        tab._render()
        ui.wait_idle(120)
    finally:  # the page is shared with the other tests
        c.span_on.set(False)
        c.profile.use.set(True)
        c.eq.use.set(False)
        c.eq_depth.set(8)
        c.eq_high.set("5000")
        tab._export_mode.set("video")
    _ok(ui)
    lv = levels(out, 0.5)
    untouched = lv[0:4] + lv[9:12]
    assert max(untouched) - min(untouched) < 1.0  # the theme tune left alone
    assert all(v < lv[0] - 10 for v in lv[5:8])


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.skipif(
    not (shutil.which("espeak-ng") or shutil.which("espeak")), reason="no offline voice"
)
def test_tts_ducks_the_video_under_the_voice(ui, media, outdir):
    from tabs.audio.tts import shared as tts_tab

    ui.reset()
    tab = ui.open("TTS Voice-Over")
    tab.engine.var.set(tts_tab.engine_system())
    tab.script.box.delete("1.0", "end")
    tab.script.box.insert("1.0", "Testing the voice over.")
    tab.load_file(media["h264"])  # 6 s of 440 Hz: on a video
    tab.video.mix_mode.set("duck")
    assert str(tab.video.orig_row.winfo_children()[1].cget("state")) == "normal"
    assert tab.video._orig_hint.cget("text") == t("tts.duck_level_hint")
    tab.video.orig_vol.set(0.0)
    out = str(outdir / "tts_duck.mp4")
    tab.output.out.set(out)
    try:
        tab._render()
        ui.wait_idle(180)
    finally:  # the page is shared with the other tests
        tab.video.mix_mode.set("mix")
        tab.video.orig_vol.set(0.5)
        tab.output.mode.set("standalone")
        tab._mode_changed()
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(6.0, abs=0.15)
    tone = levels(out, 0.5, pre="bandpass=f=440:w=40,bandpass=f=440:w=40")
    assert min(tone[1:3]) < tone[-1] - 15  # silenced while speaking at the start
    assert abs(tone[-1] - tone[-2]) < 1.0  # back to full once the voice is done


def _waveform_loaded(ui, path):
    tab = ui.open("Waveform Editor")
    tab.src_row.set(path)
    ui.pump(0.3)
    ui.wait_idle(60)
    for _ in range(100):
        if tab.view.peaks:
            break
        ui.pump(0.1)
    return tab


def _select(tab, start, end):
    tab.view.mark_in, tab.view.mark_out = start, end
    tab._sync_marks()


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_waveform_bleep_and_play_selection(ui, media, outdir, monkeypatch):
    from core import hardware

    ui.reset()
    tab = _waveform_loaded(ui, media["h264"])  # 6 s of 440 Hz
    _select(tab, 2.0, 3.0)
    tab._add_region("bleep")
    assert tab._regions == [(2.0, 3.0, "bleep", 0.0)]
    assert tab._region_list.get(0).endswith("[BLEEP]")
    # heard: 1.5 - 3.5 s, bleeped from 0.5 to 1.5 s into it
    played = []
    monkeypatch.setattr(hardware, "launch_preview", lambda path: played.append(path) or object())
    _select(tab, 1.5, 3.5)
    tab._play_selection()
    ui.wait_for(lambda: bool(played), 60)
    assert ff.probe(played[0], use_cache=False).duration == pytest.approx(2.0, abs=0.05)
    beep = levels(played[0], 0.25, pre="bandpass=f=1000:w=50,bandpass=f=1000:w=50")
    assert min(beep[3:5]) > max(beep[0:2]) + 30
    # exported
    tab._export_mode.set("audio")
    out = str(outdir / "bleeped.wav")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(120)
    _ok(ui)
    beep = levels(out, 0.5, pre="bandpass=f=1000:w=50,bandpass=f=1000:w=50")
    voice = levels(out, 0.5, pre="bandpass=f=440:w=40,bandpass=f=440:w=40")
    assert min(beep[4:6]) > max(beep[0:3]) + 30  # the tone, between 2 and 3 s only
    assert voice[5] < min(voice[0:3]) - 30  # and the sound under it muted
    tab._clear_regions()
    tab._export_mode.set("video")


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_ducker_music_starts_later_and_fades(ui, media, outdir, tmp_path):
    import subprocess

    music = str(tmp_path / "intro_then_song.wav")  # 2 s of 1 kHz "intro", then 220 Hz
    subprocess.run(
        [
            ff.ffmpeg_path(),
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=1000:d=2[a];sine=220:d=8[b];[a][b]concat=n=2:v=0:a=1",
            music,
        ],
        check=True,
    )
    ui.reset()
    tab = ui.open("Music Ducker")
    tab._src_var.set(media["h264"])  # 6 s
    tab._music_var.set(music)
    tab._normalize.set(False)
    tab.timing.start.set(2.0)
    tab.timing.fade_in.set("1.5")
    tab.timing.fade_out.set("1.5")
    out = str(outdir / "ducked_faded.mp4")
    tab._out_var.set(out)
    try:
        tab._render()
        ui.wait_idle(120)
    finally:  # the page is shared with the other tests
        tab._normalize.set(True)
        tab.timing.start.set(0.0)
        tab.timing.fade_in.set("0")
        tab.timing.fade_out.set("0")
    _ok(ui)
    intro = levels(out, 0.5, pre="bandpass=f=1000:w=50,bandpass=f=1000:w=50")
    song = levels(out, 0.5, pre="bandpass=f=220:w=30,bandpass=f=220:w=30")
    assert max(intro) < -60  # the intro skipped
    middle = song[5]  # 2.5-3 s: full level
    assert song[0] < middle - 10 and song[-1] < middle - 10  # faded in and out
    assert abs(song[4] - middle) < 1.5


@pytest.mark.gui
def test_ducker_bad_fade_is_said(ui, media):
    ui.reset()
    tab = ui.open("Music Ducker")
    tab._src_var.set(media["h264"])
    tab._music_var.set(media["mp3"])
    tab.timing.fade_in.set("soon")
    try:
        tab._render()
    finally:
        tab.timing.fade_in.set("0")
    assert "Fade in" in str(ui.dialogs.warnings()) and not ui.ffmpeg_commands()


@pytest.mark.gui
def test_karaoke_two_lines_reaches_the_job(ui, media, outdir, monkeypatch):
    from tabs.audio import karaoke

    ui.reset()
    tab = ui.open("Karaoke Generator")
    monkeypatch.setattr(karaoke, "_whisper_ok", lambda: True)
    queued = []
    monkeypatch.setattr(tab, "enqueue_render", lambda *a, **kw: queued.append(kw) or "t1")
    tab._src_var.set(media["h264"])
    tab._out_var.set(str(outdir / "karaoke.mp4"))
    tab._two_lines.set(True)
    try:
        tab._generate()
    finally:  # the page is shared with the other tests
        tab._two_lines.set(False)
        tab._progress.stop()
        tab._btn_go.config(state="normal")
        tab._btn_stop.config(state="disabled")
    _ok(ui)
    settings = queued[0]["work"].args[2]
    assert settings.two_lines is True


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_converter_speed(ui, media, outdir):
    from core.ops import audio_export as ae

    ui.reset()
    tab = ui.fresh("Audio Converter")  # no trim or effects left by earlier tests
    tab.src_var.set(media["mp3"])  # 8 s: 220 Hz left, 330 Hz right
    tab.fmt.box.value = ae.AudioFormat.WAV
    tab._format_changed()
    tab.effects.speed.set("1.6")
    tab.effects.fade_out.set("1")
    out = str(outdir / "faster.wav")
    tab.out_var.set(out)
    try:
        tab._export()
        ui.wait_idle(120)
    finally:  # the page is shared with the other tests
        tab.effects.speed.set("1")
        tab.effects.fade_out.set("0")
    _ok(ui)
    assert ff.probe(out, use_cache=False).duration == pytest.approx(5.0, abs=0.1)
    low = levels(out, 0.5, pre="pan=mono|c0=c0,bandpass=f=220:w=30,bandpass=f=220:w=30")
    sped = levels(out, 0.5, pre="pan=mono|c0=c0,bandpass=f=352:w=30,bandpass=f=352:w=30")
    assert low[3] > sped[3] + 20  # still 220 Hz, not 352: the pitch kept
    assert abs(low[1] - low[6]) < 1.0
    assert low[-1] < low[6] - 6  # the fade out at the new end


@pytest.mark.gui
def test_converter_speed_out_of_range_is_said(ui, media):
    ui.reset()
    tab = ui.open("Audio Converter")
    tab.src_var.set(media["mp3"])
    tab.effects.speed.set("10")
    try:
        tab._export()
    finally:
        tab.effects.speed.set("1")
    assert "Speed" in str(ui.dialogs.warnings()) and not ui.ffmpeg_commands()


@pytest.mark.gui
def test_midifier_melody_and_every_instrument(ui, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from core import midi
    from tabs import common

    ui.reset()
    tab = ui.open("MIDIfier")
    ui.wait_idle(30)
    box = next(w for w in ui.walk(tab) if w.winfo_class() == "TCombobox")
    assert len(box.cget("values")) == 128  # every General MIDI instrument
    assert tab.options.program.get() == "0 - Acoustic Grand Piano"  # as before
    jobs = []
    monkeypatch.setattr(common, "queue_job", lambda _tab, job, **_kw: jobs.append(job))
    monkeypatch.setattr(tab, "_player", lambda: ("fluidsynth", "font.sf2"))
    src = str(tmp_path / "tune.wav")
    open(src, "wb").close()
    monkeypatch.setattr(tab, "_audio_source", lambda _src: SimpleNamespace(duration=1.0))
    tab.src_var.set(src)
    tab.out_var.set(str(tmp_path / "tune_midified.mp3"))
    tab.options.melody.set(True)
    tab.options.program.set(f"71 - {midi.GM_PROGRAMS[71]}")
    try:
        tab._run()
    finally:  # the page is shared with the other tests
        tab.options.melody.set(False)
        tab.options.program.set("0 - Acoustic Grand Piano")
    settings = jobs[0].work.__self__.settings
    assert settings.melody is True and settings.program == 71
