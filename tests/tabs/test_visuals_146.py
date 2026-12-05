"""1.4.6 additions to the first group of visual tools, through the real pages."""

from __future__ import annotations

import pytest

from tabs.visuals import media_gen

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]


@pytest.fixture(scope="module")
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


def _no_errors(ui):
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert not ui.dialogs.warnings(), ui.dialogs.warnings()


def test_media_generator_sync_test_with_timecode(ui, outdir):
    ui.reset()
    tab = ui.open("Media Generator")
    tab.pattern_var.set(media_gen.PATTERNS["sync"])
    tab._pattern_changed()
    assert tab.audio() == "beeps"  # the sync pattern brings its beeps
    assert tab.timecode_chk.winfo_manager() == "grid"
    tab.timecode_var.set(True)
    tab.size_var.set("1280×720 (HD)")
    tab.dur_var.set("3")
    out = str(outdir / "sync.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _no_errors(ui)
    ui.assert_media(out, video=True, audio=True, min_duration=2.9, max_duration=3.1)
    tab.pattern_var.set(media_gen.PATTERNS["none"])
    tab._pattern_changed()
    assert tab.timecode_chk.winfo_manager() == ""  # no picture, no timecode
