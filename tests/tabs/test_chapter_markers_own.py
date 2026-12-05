"""Chapter Markers: a video's own chapters fill a fresh list, and "From the video"
adds them to one that has some already."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core import filters as fl
from core import proc
from core.ops.shared import chapters_cmd

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]


@pytest.fixture
def chaptered(tmp_path, media):
    meta = fl.write_ffmetadata(
        str(tmp_path / "meta.txt"), chapters=[(0, 2, "Opening"), (2, 4, ""), (4, 6, "Credits")]
    )
    out = str(tmp_path / "chaptered.mkv")
    assert proc.run(chapters_cmd(media["h264"], meta, out), timeout=60).ok
    ff.probe(out, use_cache=False)
    return out


def _rows(tab):
    return [tuple(tab.tree.item(i, "values")) for i in tab.tree.get_children()]


def test_a_fresh_list_starts_from_the_videos_chapters(ui, chaptered):
    ui.reset()
    tab = ui.open("Chapter Markers")
    tab.chapters.clear()
    tab._refresh_tree()
    tab.src_var.set(chaptered)
    ui.wait_for(lambda: tab.file_path == chaptered, 10)
    assert _rows(tab) == [("0:00", "Opening"), ("0:02", "Chapter 2"), ("0:04", "Credits")]
    assert "Chapters read from the video: 3" in tab.dur_lbl.cget("text")
    assert not ui.dialogs.errors() and not ui.dialogs.warnings()


def test_from_the_video_adds_them_to_a_list_that_has_some(ui, chaptered, media):
    ui.reset()
    tab = ui.open("Chapter Markers")
    tab.chapters.clear()
    tab._refresh_tree()
    tab.src_var.set(media["h264"])  # no chapters of its own
    ui.wait_for(lambda: tab.file_path == media["h264"], 10)
    tab._from_video()
    assert any(d[0] == "showinfo" for d in ui.dialogs.log) and not tab.chapters

    tab._add_chapter(3.0, "My own")
    tab.src_var.set(chaptered)
    ui.wait_for(lambda: tab.file_path == chaptered, 10)
    assert [c.title for c in tab.chapters] == ["My own"]  # a list in progress is left alone
    tab._from_video()
    assert [c.title for c in tab.chapters] == ["Opening", "Chapter 2", "My own", "Credits"]
    tab._from_video()  # again: nothing twice
    assert len(tab.chapters) == 4


def test_the_export_box_saves_the_list(ui, chaptered, tmp_path, monkeypatch):
    from tabs.social import chapter_markers as page

    ui.reset()
    tab = ui.open("Chapter Markers")
    tab.chapters.clear()
    tab._refresh_tree()
    tab.src_var.set(chaptered)
    ui.wait_for(lambda: tab.file_path == chaptered, 10)
    out = tmp_path / "chapters.vtt"
    monkeypatch.setattr(page.dialogs, "asksaveasfilename", lambda **_k: str(out))
    tab.export._save_vtt()
    text = out.read_text(encoding="utf-8")
    assert text.startswith("WEBVTT") and "Opening" in text and "Credits" in text
