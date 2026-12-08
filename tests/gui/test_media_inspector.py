"""Media Inspector on the Qt window: everything inside a file, and damage found."""

from __future__ import annotations

import pytest

from tests.test_media_inspector import _damaged_copy

pytestmark = [pytest.mark.qt]


def _open(qt, path):
    page = qt.open("media_inspector")
    page.load_file(path)
    qt.wait_for(lambda: page.info is not None or "Not a readable" in page.summary, 30)
    return page


def test_the_page_shows_its_parts(qt):
    qt.open("media_inspector")
    texts = qt.texts("media_inspector")
    for text in ("Media Inspector", "Copy report", "Check for damage", "Raw JSON"):
        assert text in texts


@pytest.mark.ffmpeg
def test_streams_summary_and_preview(qt, media):
    page = _open(qt, media["hevc10"])
    rows = page.rows
    assert any(r[1] == "video" and "hevc" in r[2] for r in rows)
    assert any(r[1] == "audio" and "opus" in r[2] for r in rows)
    assert "10-bit" in page.summary
    qt.wait_for(lambda: page.preview.current_image() is not None, 30)
    report = page.report_text()
    assert "hevc" in report and "Streams" in report
    assert '"streams"' in page.json_txt.text
    page.copy_report()
    from PySide6.QtGui import QGuiApplication

    assert "hevc" in QGuiApplication.clipboard().text()


@pytest.mark.ffmpeg
def test_an_unreadable_file_is_explained(qt, media, tmp_path):
    junk = tmp_path / "junk.mp4"
    junk.write_bytes(b"nope" * 50)
    page = _open(qt, str(junk))
    assert page.info is None and page.summaryTone == "bad"
    page = _open(qt, media["mp3"])  # sound only: no picture, no trouble
    assert page.length == 0


@pytest.mark.ffmpeg
def test_the_raw_json_is_exported(qt, media, tmp_path):
    import json

    page = _open(qt, media["h264"])
    out = tmp_path / "probe.json"
    qt.choose_file(str(out))
    page.export_json()
    assert json.loads(out.read_text(encoding="utf-8"))["streams"]


@pytest.mark.ffmpeg
def test_damage_found(qt, media, tmp_path):
    for path, level in ((media["h264"], "ok"), (_damaged_copy(media["h264"], tmp_path), "warn")):
        page = _open(qt, path)
        page.check_damage()
        assert "Checking" in page.checkText
        qt.wait_for(lambda: page.check_report is not None, 60)  # noqa: B023
        notes = page.notes_text()
        if level == "ok":
            assert page.check_report.count == 0 and "No damage found" in notes
        else:
            assert page.check_report.count > 0 and "decoding error" in notes
        assert page.checkText == "Check for damage"
