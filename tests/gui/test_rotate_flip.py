"""Rotate & Flip on the Qt window: turned losslessly or re-encoded, straightened."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("rotate_flip")
    texts = qt.texts("rotate_flip")
    assert "Rotate & Flip" in texts
    assert "180°" in texts
    assert "Several files at once…" in texts
    assert "APPLY" in texts


def test_nothing_chosen_says_so(qt):
    page = qt.open("rotate_flip")
    page.src_row.set("")
    page.render()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
@pytest.mark.parametrize("lossless", [True, False])
def test_rotate(qt, media, tmp_path, lossless):
    page = qt.open("rotate_flip")
    page.src_row.set(media["nasty"])
    page.src_row.flush()
    page.rot_var.set(90)
    page.hflip_var.set(True)
    page.lossless_var.set(lossless)
    out = str(tmp_path / f"rot_{lossless}.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error"), qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.require_video().display_size == (720, 1280) and info.has_audio
    assert "720" in page.infoText and "1280" in page.infoText
    page.hflip_var.set(False)


@pytest.mark.ffmpeg
def test_straighten_keeps_the_size(qt, media, tmp_path):
    page = qt.open("rotate_flip")
    page.src_row.set(media["h264"])
    page.src_row.flush()
    page.rot_var.set(0)
    page.tilt_var.set(4.5)
    page.lossless_var.set(True)  # straightening re-encodes anyway
    out = str(tmp_path / "straight.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert "re-encoding" in page.log.text
    assert ff.probe(out, use_cache=False).require_video().display_size == (1280, 720)
    page.tilt_var.set(0)
    page.rot_var.set(90)


@pytest.mark.ffmpeg
def test_several_files_at_once(qt, media, tmp_path):
    import shutil

    page = qt.open("rotate_flip")
    paths = []
    for name in ("a.mp4", "b.mp4"):
        shutil.copy(media["h264"], tmp_path / name)
        paths.append(str(tmp_path / name))
    page.lossless_var.set(True)
    qt.choose_file(paths)
    page.renderMany()
    qt.wait_idle()
    for name in ("a_rotated.mp4", "b_rotated.mp4"):
        info = ff.probe(str(tmp_path / name), use_cache=False)
        assert info.require_video().display_size == (720, 1280)
