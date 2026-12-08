"""Side-by-Side on the Qt window: two clips side by side, four in a grid."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    page = qt.open("side_by_side")
    texts = qt.texts("side_by_side")
    assert "Side-by-Side" in texts
    assert "Divider line" in texts
    assert len(page.clips) == 4


def test_a_missing_second_clip_is_explained(qt, media):
    page = qt.open("side_by_side")
    page.rows[0].set(media["h264"])
    page.rows[1].set("")
    page.render()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_a_start_after_the_end_is_explained(qt, media):
    page = qt.open("side_by_side")
    page.rows[0].set(media["h264"])
    page.rows[1].set(media["h264_b"])
    page.starts[1].var.set("99")
    page.render()
    assert "start after it ends" in qt.messages("warning")[-1]
    page.starts[1].var.set("0")


@pytest.mark.ffmpeg
def test_a_grid_of_four(qt, media, tmp_path):
    page = qt.open("side_by_side")
    keys = ("h264", "vertical_noaudio", "hevc10", "nasty")
    for row, key in zip(page.rows, keys, strict=True):
        row.set(media[key])
    page.layout_var.set(page.layoutChoices[2])  # 2x2 grid
    page.length_var.set(page.lengthChoices[1])  # loop to the longest
    page.audio_var.set(page.audioChoices[2])  # mix
    page.size_var.set("1280×720")
    out = str(tmp_path / "grid.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.layout_var.set(page.layoutChoices[0])
    page.length_var.set(page.lengthChoices[0])
    page.audio_var.set(page.audioChoices[0])
    page.size_var.set("1920×1080")
    for row in page.rows[2:]:
        row.set("")
    assert not qt.messages("error"), qt.messages("error")
    info = ff.probe(out, use_cache=False)
    longest = max(ff.duration_of(media[k]) for k in keys)
    assert info.duration == pytest.approx(longest, abs=0.15) and info.has_audio
    assert info.require_video().display_size == (1280, 720)
