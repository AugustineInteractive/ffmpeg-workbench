"""Video Collage: each clip's name on its picture, a typed name in place of the file's."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core import grid
from tabs.social import collage

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]


def test_names_on_the_collage_and_a_clip_renamed(ui, media, outdir, monkeypatch):
    ui.reset()
    tab = ui.open("Video Collage")
    tab.clips.clear()
    for key in ("h264", "h264_b"):
        tab.load_file(media[key])
    ui.wait_for(lambda: len(tab.clips.slots) == 2)
    tab.clips.listbox.selection_set(1)
    ui.dialogs.push("askstring", "  Camera B  ")
    tab.clips.rename()
    assert tab.clips.slots[1].shown_name == "Camera B"
    assert "(Camera B)" in tab.clips.listbox.get(1)
    assert tab.clips.slots[0].shown_name == "h264_720p30_aac"  # the file's name, without .mp4

    written: list[dict[int, str]] = []
    real = grid.names_script

    def spy(placed, names, canvas, font="Montserrat"):
        written.append(dict(names))
        return real(placed, names, canvas, font)

    monkeypatch.setattr(grid, "names_script", spy)
    tab.layout.var.set(collage.LAYOUTS["2x1"].label)
    tab._set_out_size(1920, 1080)  # (another test may have left a size of its own)
    tab._loop_var.set(True)
    tab._length_var.set(collage.LENGTHS["shortest"])
    tab.names.on.set(True)
    out = str(outdir / "named_collage.mp4")
    tab._out_var.set(out)
    tab._render()
    ui.wait_idle(240)
    assert not ui.dialogs.errors() and not ui.dialogs.warnings()
    assert written == [{0: "h264_720p30_aac", 1: "Camera B"}]
    info = ff.probe(out, use_cache=False)
    assert (info.width, info.height) == (1920, 1080)
