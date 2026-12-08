"""Metadata Cleaner on the Qt window: personal metadata found and removed, losslessly."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core import metaclean as mc
from tests.engine.test_metadata_cleaner import phone_video  # noqa: F401 - the fixture

pytestmark = [pytest.mark.qt]


def _fresh(qt, *paths):
    page = qt.open("metadata_cleaner")
    page.clear()
    for path in paths:
        page.load_file(path)
    return page


def test_the_page_shows_its_settings(qt):
    qt.open("metadata_cleaner")
    texts = qt.texts("metadata_cleaner")
    assert "Metadata Cleaner" in texts and "CLEAN FILES" in texts
    assert "Cover picture" in texts


def test_nothing_to_clean_says_so(qt, tmp_path):
    page = _fresh(qt)
    page.render()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_a_folder_must_be_chosen(qt, media):
    page = _fresh(qt, media["h264"])
    page.where_var.set("folder")
    page.render()
    page.where_var.set("next")
    page.clear()
    assert any("folder" in m for m in qt.messages("warning"))


@pytest.mark.ffmpeg
def test_cleaned_losslessly(qt, phone_video):  # noqa: F811
    page = _fresh(qt, phone_video)
    assert any(r["text"].startswith("Location") for r in page.rows)
    page.render()
    qt.wait_idle()
    page.clear()
    assert not qt.messages("error"), qt.messages("error")
    out = phone_video.replace(".mp4", " (clean).mp4")
    before, after = ff.probe(phone_video), ff.probe(out, use_cache=False)
    assert mc.leftovers(mc.inspect(after)) == []
    assert after.require_video().rotation == before.require_video().rotation != 0
    assert after.require_audio().tags.get("language") == "eng"
    raw = open(out, "rb").read()
    for secret in (b"Alice", b"iPhone", b"51.5074", b"Lavf"):
        assert secret not in raw


@pytest.mark.ffmpeg
def test_unticked_tags_stay_and_new_tags_are_added(qt, phone_video):  # noqa: F811
    page = _fresh(qt, phone_video)
    found = page.findings[phone_video]
    title = next(i for i, f in enumerate(found) if f.label == "title")
    make = next(i for i, f in enumerate(found) if f.label.endswith(".make"))
    for i in (title, make):
        page.toggle(phone_video, i)
    assert next(r for r in page.rows if r["index"] == title)["kept"]
    page.tags_on.set(True)
    page.tag_vars["artist"].set("Someone Else")
    page.render()
    qt.wait_idle()
    page.tags_on.set(False)
    page.tag_vars["artist"].set("")
    page.clear()
    assert not qt.messages("error"), qt.messages("error")
    tags = ff.probe(phone_video.replace(".mp4", " (clean).mp4"), use_cache=False).tags
    assert tags.get("title") == "Holiday with Alice" and tags.get("artist") == "Someone Else"
    assert tags.get("com.apple.quicktime.make") == "Apple"


@pytest.mark.ffmpeg
def test_photos_are_cleaned_too(qt, phone_video, tmp_path):  # noqa: F811
    from core import photo_meta as pm
    from tests.test_photo_meta import _exif, _picture, _segment

    plain = _picture(tmp_path, ".jpg")
    photo = tmp_path / "IMG_0002.jpg"
    photo.write_bytes(plain[:2] + _segment(0xE1, b"Exif\0\0" + _exif()) + plain[2:])
    page = _fresh(qt, phone_video, str(photo))
    rows = [r["text"] for r in page.rows if r["path"] == str(photo) and not r["file"]]
    assert any("GPS location" in r for r in rows) and any("Camera model" in r for r in rows)
    page.render()
    qt.wait_idle()
    page.clear()
    assert not qt.messages("error"), qt.messages("error")
    out = tmp_path / "IMG_0002 (clean).jpg"
    assert pm.inspect(str(out)) == [] and b"PhoneCo" not in out.read_bytes()
