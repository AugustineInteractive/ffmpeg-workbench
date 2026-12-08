"""Crossfader on the Qt window: two clips joined with a transition, a quick preview
played in the page, a clip too short for its transition explained."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _empty(page) -> None:
    for row in list(page.clip_rows):
        page.rowAct(row, "remove")
    for row in page.clip_rows:
        row.clear()


def test_the_page_shows_its_settings(qt):
    page = qt.open("crossfader")
    texts = qt.texts("crossfader")
    assert "Crossfader" in texts
    assert "Use different transition for each clip pair" in texts
    assert "RENDER CROSSFADE" in texts
    assert len(page.rows) == 2


def test_one_clip_is_not_enough(qt, media):
    page = qt.open("crossfader")
    _empty(page)
    page.load_file(media["h264"])
    assert not page.ready
    page.render()
    assert "two clips" in qt.messages("warning")[-1]
    _empty(page)


@pytest.mark.ffmpeg
def test_the_list_and_its_transitions(qt, media):
    page = qt.open("crossfader")
    _empty(page)
    assert page.load_file(media["h264"]) and page.load_file(media["h264_b"])
    assert page.load_file(media["vp9"])
    assert len(page.rows) == 3 and page.ready
    assert "clips" in page.summary
    page.rowAct(page.clip_rows[2], "up")
    assert page.clip_rows[1].clip.path == media["vp9"]
    page.per_clip_trans.set(True)
    page.clip_rows[1].trans_var.set("wipeleft")
    assert page.transitions()[0] == "wipeleft"
    page.per_clip_trans.set(False)
    before = page.trans_type_var.get()
    page.act("surprise")
    assert page.trans_type_var.get() != before
    assert all(r.trans_var.get() == page.trans_type_var.get() for r in page.clip_rows)
    page.trans_type_var.set(before)
    page.trans_dur_var.set("30")
    assert page.problem  # clips too short for such long transitions
    page.render()
    assert qt.messages("warning")
    page.trans_dur_var.set("1.0")
    page.clip_rows[0].var.set("/nowhere/at/all.mp4")
    page.rowAct(page.clip_rows[0], "typed")
    assert page.clip_rows[0].bad
    _empty(page)


@pytest.mark.ffmpeg
def test_joined_with_a_crossfade(qt, media, tmp_path):
    page = qt.open("crossfader")
    _empty(page)
    assert page.load_file(media["h264"]) and page.load_file(media["h264_1080p25"])
    out = str(tmp_path / "tab.mp4")
    page.out_var.set(out)
    page.trans_dur_var.set("1.0")
    page.encoder.set_codec("h264")
    page.render()
    qt.wait_idle()
    assert not qt.messages("error"), qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.has_audio
    assert 9.5 <= info.duration <= 10.5
    assert info.require_video().width == 1280
    # the quick preview plays in the page
    page.act("preview")
    assert page.preview_job.busy
    qt.wait_idle()
    assert page.preview.path and page.preview.path.endswith("preview.mp4")
    qt.wait_for(lambda: not page.preview.playing, timeout=60)  # played once, to the end
    _empty(page)
