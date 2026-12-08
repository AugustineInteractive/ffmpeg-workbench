"""Metadata Cleaner: finds personal metadata and removes it without re-encoding."""

import subprocess

import pytest

from core import ffmpeg as ff
from core import metaclean as mc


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
