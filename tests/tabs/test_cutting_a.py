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
