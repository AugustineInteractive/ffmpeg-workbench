"""Video Collage on the Qt window: the layout editor, the clips, the render."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]

FOUR = ("h264", "vertical_noaudio", "hevc10", "vp9")


def _open(qt, media=None, keys: tuple[str, ...] | list[str] = ()):
    from gui.pages.social.collage import page as mod

    page = qt.open("collage")
    page.clips.clear()
    page.layout.var.set(mod.LAYOUTS["auto"].label)
    for key in keys:
        page.load_file((media or {})[key])
    qt.wait_for(lambda: not page.clips.reading(), 60)
    qt.wait_for(lambda: page._job is None, 5)
    return page, mod


def test_the_page_shows_its_settings(qt):
    _open(qt)
    texts = qt.texts("collage")
    assert "Video Collage" in texts
    assert "Show each clip's name on its picture" in texts


def test_an_empty_auto_layout_shows_places_to_fill(qt):
    page, _mod = _open(qt)
    assert len(page.cells) == 4  # four places to drop clips into
    assert all(0 <= c["x"] <= 1 and 0 < c["w"] <= 1 for c in page.cells)


def test_a_fixed_grid_has_its_places(qt):
    page, mod = _open(qt)
    page.layout.var.set(mod.LAYOUTS["3x3"].label)
    qt.wait_for(lambda: len(page.cells) == 9, 5)
    page.layout.var.set(mod.LAYOUTS["pip"].label)
    qt.wait_for(lambda: len(page.cells) == 3, 5)
    assert page.cells[0]["w"] == 1.0 and page.cells[1]["w"] < 0.3
    page.layout.var.set(mod.LAYOUTS["auto"].label)


def test_not_enough_clips_is_explained(qt, media):
    page, mod = _open(qt, media, ["h264"])
    page.layout.var.set(mod.LAYOUTS["2x2"].label)
    page.render()
    page.layout.var.set(mod.LAYOUTS["auto"].label)
    assert "This layout needs 4 clips - 1 added." in qt.messages("warning")


@pytest.mark.ffmpeg
def test_clips_are_read_with_pictures_and_can_be_placed(qt, media):
    page, _mod = _open(qt, media, FOUR[:3])
    rows = page.clips.rows
    assert [r["index"] for r in rows] == [0, 1, 2]
    assert all(r["thumb"].startswith("file:") for r in rows)  # each place shows its clip
    first = page.clips.slots[0].path
    page.clips.swap(0, 2)  # dragged onto another place: they swap
    assert page.clips.slots[2].path == first and page.clips.chosen == 2
    page.clips.drop([media["vp9"]], 1)  # files dropped on place 2 go in there
    qt.wait_for(lambda: not page.clips.reading(), 30)
    assert page.clips.slots[1].path == media["vp9"] and len(page.clips.slots) == 4
    page.clips.select(0, False)
    page.clips.select(1, True)  # Ctrl: several
    before = [c.path for c in page.clips.slots]
    page.clips.move(1)  # both one place down, together
    assert page.clips.selected == [1, 2]
    assert [c.path for c in page.clips.slots] == [before[2], before[0], before[1], before[3]]
    page.clips.rename(0, "  Left  ")
    assert page.clips.slots[0].shown_name == "Left"
    page.clips.remove_selected()
    assert len(page.clips.slots) == 2


@pytest.mark.ffmpeg
@pytest.mark.parametrize("layout,mode", [("2x2", "longest"), ("pip", "shortest")])
def test_collage(qt, media, tmp_path, layout, mode):
    page, mod = _open(qt, media, FOUR)
    page.layout.var.set(mod.LAYOUTS[layout].label)
    page._length_var.set(mod.LENGTHS[mode])
    page._loop_var.set(False)
    page._audio_mode.set(mod.AUDIO_MODES["mix"])
    page.names.on.set(layout == "2x2")
    out = tmp_path / f"collage_{layout}.mp4"
    page._out_var.set(str(out))
    page.render()
    qt.wait_idle()
    page.layout.var.set(mod.LAYOUTS["auto"].label)
    page._length_var.set(mod.LENGTHS["longest"])
    page._loop_var.set(True)
    page._audio_mode.set(mod.AUDIO_MODES["first"])
    page.names.on.set(False)
    assert not qt.messages("error") and not qt.messages("warning")
    info = ff.probe(str(out), use_cache=False)
    n = mod.LAYOUTS[layout].slots
    durs = [ff.duration_of(media[k]) for k in FOUR[:n]]
    assert info.duration == pytest.approx(max(durs) if mode == "longest" else min(durs), abs=0.15)
    assert (info.width, info.height) == (1920, 1080) and info.has_audio
