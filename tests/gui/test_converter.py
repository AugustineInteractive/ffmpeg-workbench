"""Format Converter on the Qt window: files into another container or sound format."""

from __future__ import annotations

import os
import shutil

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("converter")
    texts = qt.texts("converter")
    assert "Format Converter" in texts
    assert "CONVERT ALL" in texts
    assert "Surround sound" in texts


def test_no_files_says_so(qt):
    page = qt.open("converter")
    page.files.clear()
    page.render()
    assert qt.messages("warning")


def test_lossless_formats_have_no_quality(qt):
    from gui.pages.transcoder.converter import FORMAT_LABELS

    page = qt.open("converter")
    page.fmt_var.set(FORMAT_LABELS["wav"])
    assert not page.qualityMatters
    page.fmt_var.set(FORMAT_LABELS["mp4"])
    assert page.qualityMatters


@pytest.mark.ffmpeg
def test_several_files_converted(qt, media, outdir):
    from gui.pages.transcoder.converter import FORMAT_LABELS

    page = qt.open("converter")
    page.files.clear()
    for key in ("hevc10", "vp9", "mp3"):
        page.load_file(media[key])
    page.fmt_var.set(FORMAT_LABELS["mp4"])
    page.out_dir_var.set(str(outdir))
    page.render()
    qt.wait_idle()
    page.files.clear()
    page.out_dir_var.set("")
    assert not qt.messages("error"), qt.messages("error")
    outs = sorted(os.listdir(outdir))
    assert len([f for f in outs if f.endswith(".mp4")]) == 3, outs
    for f in outs:
        info = ff.probe(str(outdir / f), use_cache=False)
        assert info.has_audio and info.require_audio().codec in ("aac", "mp3")


@pytest.mark.ffmpeg
def test_a_folder_at_the_best_sound(qt, media, tmp_path):
    from gui.pages.transcoder.converter import FORMAT_LABELS, quality_labels

    folder = tmp_path / "in"
    folder.mkdir()
    shutil.copyfile(media["h264"], folder / "a.mp4")
    shutil.copyfile(media["h264_b"], folder / "b.mp4")
    (folder / "notes.txt").write_text("not media", encoding="utf-8")
    page = qt.open("converter")
    page.files.clear()
    qt.choose_file(str(folder))
    page.files.addFolder()
    assert [os.path.basename(p) for p in page.file_paths] == ["a.mp4", "b.mp4"]
    page.fmt_var.set(FORMAT_LABELS["mp3"])
    page.audio_quality_var.set(quality_labels()["best"])
    out = tmp_path / "out"
    page.out_dir_var.set(str(out))
    page.render()
    qt.wait_idle()
    page.files.clear()
    page.audio_quality_var.set(quality_labels()["standard"])
    page.fmt_var.set(FORMAT_LABELS["mp4"])
    page.out_dir_var.set("")
    assert not qt.messages("error"), qt.messages("error")
    for name in ("a.mp3", "b.mp3"):
        a = ff.probe(str(out / name), use_cache=False).require_audio()
        assert a.codec == "mp3" and a.bit_rate == 320_000


@pytest.mark.ffmpeg
def test_a_failure_is_reported(qt, media, outdir, tmp_path):
    from gui.pages.transcoder.converter import FORMAT_LABELS

    bad = tmp_path / "broken.mp4"
    bad.write_bytes(b"not a video at all" * 100)
    page = qt.open("converter")
    page.files.clear()
    page.load_file(media["h264"])
    page.load_file(str(bad))
    page.fmt_var.set(FORMAT_LABELS["mkv"])
    page.out_dir_var.set(str(outdir))
    page.render()
    qt.wait_idle()
    page.files.clear()
    page.fmt_var.set(FORMAT_LABELS["mp4"])
    page.out_dir_var.set("")
    errs = qt.messages("error")
    assert errs and "1 of 2" in errs[0]
    assert [f for f in os.listdir(outdir) if f.endswith(".mkv")]
