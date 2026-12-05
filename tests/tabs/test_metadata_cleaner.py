"""Metadata Cleaner: finds personal metadata and removes it without re-encoding."""

import subprocess

import pytest

from core import ffmpeg as ff
from core import metaclean as mc
from tabs.transcoder import metadata_cleaner as mod


@pytest.fixture(scope="module")
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


@pytest.fixture
def phone_video(tmp_path):
    """A 'phone' clip: GPS, make/model, title, date, rotation, chapter, cover, English audio."""
    tmp = tmp_path / "raw.mp4"
    subprocess.run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=320x240:d=2:r=30",
            "-f",
            "lavfi",
            "-i",
            "sine=f=440:d=2",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(tmp),
        ],
        check=True,
    )
    meta = tmp_path / "meta.txt"
    meta.write_text(
        ";FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=2000\ntitle=Alice's birthday\n"
    )
    out = tmp_path / "phone.mp4"
    subprocess.run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-loglevel",
            "error",
            "-display_rotation",
            "90",
            "-i",
            str(tmp),
            "-i",
            str(meta),
            "-map",
            "0",
            "-map_chapters",
            "1",
            "-c",
            "copy",
            "-movflags",
            "use_metadata_tags",
            "-metadata",
            "title=Holiday with Alice",
            "-metadata",
            "location=+51.5074-000.1278/",
            "-metadata",
            "com.apple.quicktime.make=Apple",
            "-metadata",
            "com.apple.quicktime.model=iPhone 17",
            "-metadata",
            "creation_time=2026-07-04T12:00:00Z",
            "-metadata:s:a:0",
            "language=eng",
            str(out),
        ],
        check=True,
    )
    return str(out)


def test_inspect_finds_the_personal_bits(phone_video):
    found = mc.inspect(ff.probe(phone_video)) + mc.stream_notes(phone_video)
    cats = {f.category for f in found}
    assert {"location", "device", "text", "chapters"} <= cats
    assert any("x264" in f.label for f in found)  # settings written inside the stream


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("deep", [False, True])
def test_clean_is_lossless_and_complete(ui, phone_video, deep):
    ui.reset()
    tab = ui.open("Metadata Cleaner")
    tab._clear()
    tab.load_file(phone_video)
    tab.deep.set(deep)
    tab._clean()
    ui.wait_idle(120)
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    out = phone_video.replace(".mp4", " (clean).mp4")
    before, after = ff.probe(phone_video), ff.probe(out, use_cache=False)
    left = mc.leftovers(mc.inspect(after) + (mc.stream_notes(out) if deep else []))
    assert left == [], [f.line() for f in left]
    assert (
        after.require_video().rotation == before.require_video().rotation != 0
    )  # still the right way up
    assert after.require_audio().tags.get("language") == "eng"
    assert (
        after.require_video().codec == before.require_video().codec
        and abs(after.duration - before.duration) < 0.05
    )
    raw = open(out, "rb").read()
    for secret in (b"Alice", b"iPhone", b"51.5074", b"Lavf"):
        assert secret not in raw
    if deep:
        assert b"x264 - core" not in raw

    # the video data itself is untouched (no re-encode): same packet count and sizes
    def packets(p):
        r = subprocess.run(
            [
                ff.ffprobe_path(),
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "packet=size",
                "-of",
                "csv=p=0",
                p,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return r.stdout.split()

    if not deep:
        assert packets(out) == packets(phone_video)
    else:
        assert len(packets(out)) == len(packets(phone_video))


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_unticked_tags_stay_and_new_tags_are_added(ui, phone_video):
    ui.reset()
    tab = ui.open("Metadata Cleaner")
    tab._clear()
    tab.load_file(phone_video)
    found = tab.findings[phone_video]
    title = next(i for i, f in enumerate(found) if f.label == "title")
    make = next(i for i, f in enumerate(found) if f.label.endswith(".make"))
    for i in (title, make):
        tab.toggle(f"{phone_video}::{i}")
    assert tab.tree.item(f"{phone_video}::{title}", "text").startswith(mod.KEEP)
    tab.tags_on.set(True)
    tab._tags_toggled()
    tab.tag_vars["artist"].set("Someone Else")
    tab._clean()
    ui.wait_idle(120)
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    out = phone_video.replace(".mp4", " (clean).mp4")
    tags = ff.probe(out, use_cache=False).tags
    assert tags.get("title") == "Holiday with Alice" and tags.get("artist") == "Someone Else"
    assert tags.get("com.apple.quicktime.make") == "Apple"
    raw = open(out, "rb").read()
    assert b"iPhone" not in raw and b"51.5074" not in raw  # the rest is still gone


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_photos_are_cleaned_alongside_videos(ui, phone_video, tmp_path):
    """A phone photo's GPS, camera and dates are listed and removed with the
    videos; its picture and way up stay as they were."""
    from core import photo_meta as pm
    from tests.test_photo_meta import _exif, _picture, _segment

    plain = _picture(tmp_path, ".jpg")
    photo = tmp_path / "IMG_0002.jpg"
    photo.write_bytes(plain[:2] + _segment(0xE1, b"Exif\0\0" + _exif()) + plain[2:])
    ui.reset()
    tab = ui.open("Metadata Cleaner")
    tab._clear()
    tab.load_file(phone_video)
    tab.load_file(str(photo))
    rows = [tab.tree.item(i, "text") for i in tab.tree.get_children(str(photo))]
    assert any("GPS location" in r for r in rows) and any("Camera model" in r for r in rows)
    tab.tags_on.set(True)
    tab.tag_vars["title"].set("Shared")
    tab._clean()
    ui.wait_idle(120)
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    out = tmp_path / "IMG_0002 (clean).jpg"
    assert pm.inspect(str(out)) == []
    assert b"PhoneCo" not in out.read_bytes()
    assert (tmp_path / "phone (clean).mp4").exists()
    log = tab.console.get("1.0", "end")
    assert "orientation" in log and "not photos" in log
