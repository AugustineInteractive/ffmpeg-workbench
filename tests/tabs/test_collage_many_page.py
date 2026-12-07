"""Video Collage with up to 100 clips: adding them (read in the background), the
101st refused, changing the list, the layout picture and a render."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core import grid
from tabs.social import collage
from tabs.social.collage.layout import LAYOUT_LABELS
from tests.test_collage_many import _make_clips

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]


@pytest.fixture(scope="module")
def clips101(tmp_path_factory):
    folder = tmp_path_factory.mktemp("collage clips")
    return _make_clips(str(folder), 101, lambda _i: 1)


def _fresh(ui):
    ui.reset()
    tab = ui.open("Video Collage")
    tab.clips.clear()
    return tab


def test_100_clips_are_taken_and_the_101st_is_refused(ui, clips101):
    tab = _fresh(ui)
    tab.clips.add(clips101[:99])
    assert tab.clips.reading() == 99 and not tab.clips.slots  # read in the background
    tab.load_file(clips101[99])
    tab.load_file(clips101[100])  # one too many, even while the others are being read
    ui.wait_for(lambda: not tab.clips.reading(), 120)
    assert [s.path for s in tab.clips.slots] == clips101[:100]  # in the order added
    assert tab.clips.listbox.size() == 100
    assert "At most 100 clips." in ui.console_text(tab)
    assert "100" in tab.clips.count.cget("text")
    tab.load_file(clips101[100])
    ui.pump(0.3)
    assert len(tab.clips.slots) == 100 and not tab.clips.reading()


def test_a_long_list_keeps_its_place_and_moves_several_rows(ui, clips101):
    tab = _fresh(ui)
    tab.clips.add(clips101[:100])
    ui.wait_for(lambda: len(tab.clips.slots) == 100, 120)
    lb = tab.clips.listbox
    lb.yview_moveto(1.0)
    ui.pump(0.1)
    for row in (97, 99):
        lb.selection_set(row)
    tab.clips.move(-1)
    names = [s.path for s in tab.clips.slots]
    assert names[96:100] == [clips101[i] for i in (97, 96, 99, 98)]
    assert lb.curselection() == (96, 98)  # the selection moved with them
    assert lb.yview()[0] > 0.5  # still scrolled down at the end of the list
    tab.clips.remove_selected()
    assert len(tab.clips.slots) == 98 and clips101[97] not in [s.path for s in tab.clips.slots]
    lb.selection_clear(0, "end")
    lb.selection_set(0)
    tab.clips.move(-1)  # the first can't go higher: nothing changes
    assert tab.clips.slots[0].path == clips101[0]


def test_the_layout_picture_and_a_render_of_100_clips(ui, clips101, outdir):
    tab = _fresh(ui)
    tab.clips.add(clips101[:100])
    ui.wait_for(lambda: len(tab.clips.slots) == 100, 120)
    tab.layout.var.set(collage.LAYOUTS["10x10"].label)
    tab._set_out_size(640, 360)
    tab._pad_var.set("0")
    tab._length_var.set(collage.LENGTHS["shortest"])
    tab._audio_mode.set(collage.AUDIO_MODES["mix"])
    tab._draw_preview()
    canvas = tab.layout.canvas
    assert len(canvas.find_withtag("all")) >= 100  # a space for every clip (and the frame)
    out = str(outdir / "hundred.mp4")
    tab._out_var.set(out)
    tab._render()
    ui.wait_idle(300)
    assert not ui.dialogs.errors() and not ui.dialogs.warnings()
    info = ff.probe(out, use_cache=False)
    assert (info.width, info.height) == (640, 360) and info.has_audio
    assert info.duration == pytest.approx(1.0, abs=0.15)


def test_the_bigger_grids_are_offered():
    offered = list(LAYOUT_LABELS.values())  # what the drop-down lists
    for key, cells in (("4x4", 16), ("5x5", 25), ("6x6", 36), ("8x8", 64), ("10x10", 100)):
        spec = collage.LAYOUTS[key]
        assert spec.slots == cells == spec.cols * spec.rows
        assert LAYOUT_LABELS[key] in offered
    assert max(s.slots for s in collage.LAYOUTS.values()) == grid.MAX_CLIPS
