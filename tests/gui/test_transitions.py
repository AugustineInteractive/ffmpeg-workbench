"""Transition Studio on the Qt window: families, cut points, the preview, renders."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core.ops import crossfader as xf

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    page = qt.open("transitions")
    texts = qt.texts("transitions")
    assert "Wipes" in texts and "Through black" in texts
    page.family_var.set("Wipes")
    assert "Clock wipe" in page.transitions and page.chosen == 0
    page.choose(8)
    assert page._transition() == "radial"
    page.family_var.set("Dissolves")


def test_a_missing_clip_is_explained(qt, media):
    page = qt.open("transitions")
    page.a_row.set(media["h264"])
    page.b_row.set("")
    page.render()
    assert qt.messages("warning") == ["Second clip: choose a video file."]


@pytest.mark.ffmpeg
def test_the_cut_is_previewed_on_the_page(qt, media):
    page = qt.open("transitions")
    page.a_row.set(media["h264"])
    page.b_row.set(media["h264_b"])
    page.preview()
    assert page.making
    qt.wait_for(lambda: not page.making, 120)
    assert not qt.messages("error")
    assert page.cut_preview.path and page.cut_preview.path.startswith(page._preview_dir or "-")
    page.cut_preview.clear()  # it plays (here through FFmpeg, as there's no GPU): stop it
    qt.wait_idle()


@pytest.mark.ffmpeg
def test_transition_studio_mixed_clips(qt, media, tmp_path):
    page = qt.open("transitions")
    page.a_row.set(media["h264"])
    page.b_row.set(media["vp9"])
    page.family_var.set("Wipes")
    page.dur_var.set("1.0")
    out = str(tmp_path / "trans.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error") and not qt.messages("warning")
    a, b = xf.Clip.from_info(ff.probe(media["h264"])), xf.Clip.from_info(ff.probe(media["vp9"]))
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(a.duration + b.duration - 1.0, abs=0.2)
    assert info.has_audio
    page.family_var.set("Dissolves")


@pytest.mark.ffmpeg
def test_transition_studio_cut_points(qt, media, tmp_path):
    page = qt.open("transitions")
    page.a_row.set(media["h264"])
    page.b_row.set(media["h264_b"])
    page.dur_var.set("1.0")
    page.a_until.set(99.0)  # past the first clip's end
    with pytest.raises(ValueError, match="First clip ends at"):
        page._settings()
    page.a_until.set(3.0)
    page.b_from.set(2.0)
    clips, _t, _curve = page._settings()
    assert (clips[0].start, clips[0].duration) == (0.0, 3.0) and clips[1].start == 2.0
    out = str(tmp_path / "trans_cut.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.a_until.set(None)
    page.b_from.set(None)
    assert not qt.messages("error")
    b_left = ff.duration_of(media["h264_b"]) - 2.0
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(3.0 + b_left - 1.0, abs=0.2)
    assert info.has_audio
