"""Quick Trimmer on the Qt window: lossless cuts start picture and sound together,
re-encoded cuts are frame-exact, typed marks are checked, the selection can be
cut out, and the marks move to the frame."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("trimmer")
    texts = qt.texts("trimmer")
    assert "Quick Trimmer" in texts
    assert "Keep the selection" in texts
    assert "Cut the selection out (keep the rest)" in texts
    assert "EXPORT CLIPPED SECTION" in texts


def test_nothing_loaded_says_so(qt):
    page = qt.open("trimmer")
    page.file_path = ""
    page.render()
    assert qt.messages("warning")


def test_a_file_that_is_no_video_is_refused(qt, tmp_path):
    page = qt.open("trimmer")
    bad = tmp_path / "not_a_video.mp4"
    bad.write_text("hello")
    assert not page.load_file(str(bad))
    assert qt.messages("error")


@pytest.mark.ffmpeg
def test_invalid_time_is_rejected_not_zeroed(qt, media):
    page = qt.open("trimmer")
    assert page.load_file(media["h264"])
    page._start_var.set("00:02.000")
    page._apply_typed_times()
    page._start_var.set("abc")
    page._apply_typed_times()
    assert page._start_var.get() == "00:02.000"
    assert page.timeline.get_range()[0] == pytest.approx(2.0)


@pytest.mark.ffmpeg
def test_marks_follow_the_timeline_and_step_by_a_frame(qt, media):
    page = qt.open("trimmer")
    assert page.load_file(media["h264"])  # 30 fps
    page.timeline.drag("start", 1.0)
    assert page._start_var.get() == "00:01.000"
    page.nudge("start", 1)
    assert ff.parse_time(page._start_var.get()) == pytest.approx(1 + 1 / 30, abs=1e-3)
    page.timeline.seek(4.0)
    page.mark_out()
    assert ff.parse_time(page._end_var.get()) == pytest.approx(4.0)
    assert page.timeline.get_range() == pytest.approx((1 + 1 / 30, 4.0), abs=1e-3)
    # typing a mark moves the timeline as soon as it reads as a time
    page._end_var.set("00:03.5")
    assert page.timeline.get_range()[1] == pytest.approx(3.5)
    assert "00:02.467" in page.lengthText


@pytest.mark.ffmpeg
def test_snapping_the_start_to_a_keyframe(qt, media):
    page = qt.open("trimmer")
    assert page.load_file(media["h264"])  # a keyframe every second
    qt.wait_for(lambda: bool(page.keyframeTimes))
    page._start_var.set("00:01.900")
    page._apply_typed_times()
    page.snapStart()
    assert ff.parse_time(page._start_var.get()) == pytest.approx(2.0, abs=0.04)
    page._copy_mode.set(False)
    assert page.keyframeTimes == []  # only shown while the cut is lossless
    page._copy_mode.set(True)


@pytest.mark.ffmpeg
def test_the_selection_plays_in_the_preview(qt, media):
    page = qt.open("trimmer")
    assert page.load_file(media["h264"])
    page._start_var.set("00:01.000")
    page._end_var.set("00:02.000")
    page._apply_typed_times()
    page.hotkey_actions()["preview_selection"]()
    qt.wait_for(lambda: page.preview.playing, timeout=20)
    qt.wait_for(lambda: not page.preview.playing, timeout=20)


def _trim(qt, media, tmp_path, src, marks, copy, name):
    page = qt.open("trimmer")
    assert page.load_file(media[src])
    page._cut_out.set(False)
    page._copy_mode.set(copy)
    out = str(tmp_path / name)
    page._out_var.set(out)
    page._start_var.set(marks[0])
    page._end_var.set(marks[1])
    page.render()
    qt.wait_idle()
    assert not qt.messages("error"), qt.messages("error")
    return page, out


@pytest.mark.ffmpeg
def test_lossless_trim_keeps_av_aligned(qt, media, tmp_path):
    page, out = _trim(qt, media, tmp_path, "h264", ("00:01.500", "00:03.500"), True, "ll.mp4")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.has_audio
    assert 2.4 <= info.duration <= 2.7  # from the keyframe at 1 s
    starts = {s.type: s.start_time for s in (info.video, info.audio) if s is not None}
    assert abs(starts["video"] - starts["audio"]) < 0.05, starts
    assert "keyframe" in page.log.text.lower()


@pytest.mark.ffmpeg
def test_accurate_trim_is_exact_and_8bit(qt, media, tmp_path):
    _page, out = _trim(qt, media, tmp_path, "hevc10", ("00:01.250", "00:03.250"), False, "x.mp4")
    info = ff.probe(out, use_cache=False)
    assert 1.95 <= info.duration <= 2.08
    v = info.require_video()
    assert v.codec == "h264" and v.pix_fmt == "yuv420p"


@pytest.mark.ffmpeg
def test_cut_out_keeps_the_rest(qt, media, tmp_path):
    page = qt.open("trimmer")
    assert page.load_file(media["h264"])
    page._cut_out.set(True)
    assert not page._copy_mode.get()  # cutting out always re-encodes
    page._fade_var.set("0.3")
    out = str(tmp_path / "cut_out.mp4")
    page._out_var.set(out)
    page._start_var.set("00:02.000")
    page._end_var.set("00:04.000")
    page.render()
    qt.wait_idle()
    assert not qt.messages("error"), qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.has_audio
    assert 3.9 <= info.duration <= 4.1  # 6 s - 2 s
    page._cut_out.set(False)
