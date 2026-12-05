"""1.4.6 additions to the cutting room (group a), driven through their pages."""

from __future__ import annotations

import pytest


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_crossfader_fades_the_ends_when_asked(ui, media, outdir):
    tab = ui.open("Crossfader")
    assert tab.load_file(media["h264"]) and tab.load_file(media["h264_b"])
    out = str(outdir / "x.mp4")
    argv, _ = tab._prepare(out)
    assert "fade=t=in:st=0" not in argv[argv.index("-filter_complex") + 1]  # off by default
    tab.transition.ends_var.set("1.5")
    argv, _ = tab._prepare(out)
    graph = argv[argv.index("-filter_complex") + 1]
    assert "fade=t=in:st=0:d=1.500" in graph and "afade=t=out" in graph
    tab.transition.ends_var.set("soon")  # not a number: no fade, no error
    argv, _ = tab._prepare(out)
    assert "fade=t=in:st=0" not in argv[argv.index("-filter_complex") + 1]


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_trimmer_shows_keyframes_and_snaps_the_start_to_one(ui, media, outdir):
    tab = ui.open("Quick Trimmer")
    assert tab.load_file(media["h264"])
    ui.wait_idle(60)
    assert tab.timeline.keyframes == pytest.approx([0, 1, 2, 3, 4, 5], abs=0.01)
    ui.pump(0.2)
    assert tab.timeline.canvas.find_withtag("keyframe")  # drawn on the track
    tab.marks.start.set("00:02.400")
    tab.marks.end.set("00:04.000")
    tab._apply_typed_times()
    tab._snap_start()
    assert tab.marks.start.get() == "00:02.000"
    tab._out_var.set(str(outdir / "snapped.mp4"))
    tab._run_trim()
    ui.wait_idle(120)
    assert "before your mark" not in ui.console_text(tab)  # nothing moved behind your back
    ui.assert_media(str(outdir / "snapped.mp4"), video=True, min_duration=1.9, max_duration=2.1)
    tab.export.copy.set(False)  # a frame-exact cut can start anywhere: no ticks
    ui.pump(0.2)
    assert not tab.timeline.canvas.find_withtag("keyframe")


@pytest.mark.gui
def test_trimmer_snap_before_keyframes_are_known_says_so(ui):
    tab = ui.open("Quick Trimmer")
    tab._snap_start()
    assert "keyframes" in ui.console_text(tab).lower()
