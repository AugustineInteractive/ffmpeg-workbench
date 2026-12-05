"""1.4.6 additions to the audio tools, part 2 (the pages): Voice Changer, ..."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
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
