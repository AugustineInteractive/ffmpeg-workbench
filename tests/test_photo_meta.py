"""Photos in the Metadata Cleaner: EXIF, XMP, comments and text found and removed,
the picture's bytes and its way up kept (core/photo_meta.py)."""

import hashlib
import struct
import subprocess
import zlib

import pytest

from core import ffmpeg as ff
from core import photo_meta as pm


def _exif(orientation: int = 6) -> bytes:
    """A little-endian EXIF block as a phone writes one: make, model, orientation,
    a date taken and a GPS position (51°30'N, 0°7'30"W)."""
    make, model, date = b"PhoneCo\0", b"Pocket 12 Pro\0", b"2026:05:04 10:11:12\0"
    # IFD0 at 8 (5 entries), then the EXIF IFD, the GPS IFD and the values
    exif_at = 8 + 2 + 5 * 12 + 4
    gps_at = exif_at + 2 + 12 + 4
    data_at = gps_at + 2 + 4 * 12 + 4
    blobs, entries, cursor = b"", [], data_at

    def blob(value: bytes) -> int:
        nonlocal blobs, cursor
        at = cursor
        blobs += value
        cursor += len(value)
        return at

    entries = [
        struct.pack("<HHII", 0x010F, 2, len(make), blob(make)),
        struct.pack("<HHII", 0x0110, 2, len(model), blob(model)),
        struct.pack("<HHIH2x", 0x0112, 3, 1, orientation),
        struct.pack("<HHII", 0x8769, 4, 1, exif_at),
        struct.pack("<HHII", 0x8825, 4, 1, gps_at),
    ]
    ifd0 = struct.pack("<H", 5) + b"".join(entries) + struct.pack("<I", 0)
    exif_ifd = struct.pack("<H", 1)
    exif_ifd += struct.pack("<HHII", 0x9003, 2, len(date), blob(date)) + struct.pack("<I", 0)
    lat = blob(struct.pack("<6I", 51, 1, 30, 1, 0, 1))
    lon = blob(struct.pack("<6I", 0, 1, 7, 1, 30, 1))
    gps = struct.pack("<H", 4)
    gps += struct.pack("<HHI4s", 1, 2, 2, b"N\0\0\0") + struct.pack("<HHII", 2, 5, 3, lat)
    gps += struct.pack("<HHI4s", 3, 2, 2, b"W\0\0\0") + struct.pack("<HHII", 4, 5, 3, lon)
    gps += struct.pack("<I", 0)
    tiff = b"II*\0" + struct.pack("<I", 8) + ifd0 + exif_ifd + gps
    assert len(tiff) == data_at
    return tiff + blobs


def _segment(marker: int, payload: bytes) -> bytes:
    return bytes([0xFF, marker]) + struct.pack(">H", len(payload) + 2) + payload


def _picture(tmp_path, ext: str) -> bytes:
    out = tmp_path / f"plain{ext}"
    subprocess.run(
        [
            *(ff.ffmpeg_path(), "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=96x64"),
            *("-frames:v", "1", str(out)),
        ],
        check=True,
    )
    return out.read_bytes()


def _pixels(path) -> str:
    """md5 of the decoded picture, as FFmpeg sees it (orientation not applied)."""
    raw = subprocess.run(
        [
            *(ff.ffmpeg_path(), "-v", "error", "-noautorotate", "-i", str(path)),
            *("-f", "rawvideo", "-pix_fmt", "rgb24", "-"),
        ],
        check=True,
        capture_output=True,
    ).stdout
    assert raw
    return hashlib.md5(raw).hexdigest()


def _png_chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


@pytest.mark.ffmpeg
def test_jpeg_loses_its_metadata_but_not_its_picture_or_way_up(tmp_path):
    plain = _picture(tmp_path, ".jpg")
    xmp = b"http://ns.adobe.com/xap/1.0/\0<x:xmpmeta>Somewhere</x:xmpmeta>"
    photo = (
        plain[:2]
        + _segment(0xE1, b"Exif\0\0" + _exif())
        + _segment(0xE1, xmp)
        + _segment(0xED, b"Photoshop 3.0\0IPTC caption")
        + _segment(0xFE, b"taken by Sam")
        + plain[2:]
        + b"trailing second picture"
    )
    src = tmp_path / "IMG_0001.jpg"
    src.write_bytes(photo)
    found = {(f.category, f.label): f.value for f in pm.inspect(str(src))}
    assert found[("location", "GPS location")] == "51.50000, -0.12500"
    assert found[("device", "Camera make")] == "PhoneCo"
    assert found[("device", "Camera model")] == "Pocket 12 Pro"
    assert found[("dates", "Date taken")] == "2026:05:04 10:11:12"
    assert ("text", "XMP data") in found and ("text", "Comment") in found
    assert ("text", "IPTC captions and keywords") in found
    out = tmp_path / "clean.jpg"
    assert pm.clean(str(src), str(out)) == ["The way up (EXIF orientation) kept."]
    data = out.read_bytes()
    assert pm.inspect(str(out)) == []
    for secret in (b"PhoneCo", b"Pocket", b"2026:05", b"Somewhere", b"IPTC", b"Sam", b"trailing"):
        assert secret not in data
    assert _pixels(out) == _pixels(tmp_path / "plain.jpg")
    assert pm.read_exif(data[data.index(b"Exif\0\0") :])[1] == 6  # still turned


@pytest.mark.ffmpeg
def test_png_keeps_its_colour_chunks_and_drops_its_text(tmp_path):
    plain = _picture(tmp_path, ".png")
    ihdr_end = 8 + 25
    extra = (
        _png_chunk(b"tEXt", b"Author\0Sam Smith")
        + _png_chunk(b"zTXt", b"Comment\0\0" + zlib.compress(b"my garden"))
        + _png_chunk(b"iTXt", b"Location\0\0\0en\0\0Home")
        + _png_chunk(b"tIME", struct.pack(">HBBBBB", 2026, 5, 4, 10, 11, 12))
        + _png_chunk(b"eXIf", _exif(orientation=1))
        + _png_chunk(b"gAMA", struct.pack(">I", 45455))
    )
    src = tmp_path / "shot.png"
    src.write_bytes(plain[:ihdr_end] + extra + plain[ihdr_end:])
    found = {(f.category, f.label): f.value for f in pm.inspect(str(src))}
    assert found[("text", "Author")] == "Sam Smith"
    assert found[("text", "Comment")] == "my garden"
    assert found[("text", "Location")] == "Home"
    assert found[("dates", "Date changed")] == "2026-05-04 10:11:12"
    assert ("location", "GPS location") in found
    out = tmp_path / "clean.png"
    assert pm.clean(str(src), str(out)) == []  # upright: no EXIF at all
    data = out.read_bytes()
    assert pm.inspect(str(out)) == [] and b"gAMA" in data and b"eXIf" not in data
    assert _pixels(out) == _pixels(src)


def test_webp_drops_exif_and_xmp_and_fixes_its_flags(tmp_path):
    def chunk(kind: bytes, body: bytes) -> bytes:
        return kind + struct.pack("<I", len(body)) + body + b"\0" * (len(body) & 1)

    vp8x = bytes([0x08 | 0x04, 0, 0, 0]) + (95).to_bytes(3, "little") + (63).to_bytes(3, "little")
    body = (
        chunk(b"VP8X", vp8x)
        + chunk(b"VP8L", b"\x2f" + b"\0" * 9)
        + chunk(b"EXIF", _exif(orientation=3))
        + chunk(b"XMP ", b"<x:xmpmeta>Somewhere</x:xmpmeta>")
    )
    src = tmp_path / "pic.webp"
    src.write_bytes(b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + body)
    labels = {f.label for f in pm.inspect(str(src))}
    assert {"GPS location", "Camera make", "XMP data"} <= labels
    out = tmp_path / "clean.webp"
    pm.clean(str(src), str(out))
    data = out.read_bytes()
    assert struct.unpack_from("<I", data, 4)[0] == len(data) - 8
    assert b"Somewhere" not in data and b"PhoneCo" not in data
    assert data[20] & 0x0C == 0x08  # EXIF (the way up only) and no XMP
    assert pm.inspect(str(out)) == []


def test_not_a_photo(tmp_path):
    junk = tmp_path / "fake.jpg"
    junk.write_bytes(b"not a picture at all")
    with pytest.raises(pm.PhotoError):
        pm.inspect(str(junk))
    cut = tmp_path / "cut.jpg"
    cut.write_bytes(b"\xff\xd8" + _segment(0xE1, b"Exif\0\0" + _exif())[:20])
    with pytest.raises(pm.PhotoError):
        pm.clean(str(cut), str(tmp_path / "out.jpg"))
