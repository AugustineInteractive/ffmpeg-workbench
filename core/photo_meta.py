"""
core/photo_meta.py  -  Personal metadata in photos (JPEG, PNG, WebP), found and removed

The Metadata Cleaner's photo half.  A phone photo says where it was taken (GPS),
with what (make, model, lens, serial number), when, and often by whom - in its
EXIF block, and in XMP, IPTC, comments and text chunks.  ``inspect(path)`` lists
that; ``clean(src, out)`` copies the photo without it.

Nothing is decoded or re-saved: the file's own blocks are copied byte for byte,
and only the metadata blocks are left out, so the picture is exactly the same.
What showing it needs stays: the colour profile, and the way up - when the
camera stored the photo turned (EXIF orientation), a tiny new EXIF block with
only that is written, or the photo would show sideways.
"""

from __future__ import annotations

import os
import struct
import zlib
from collections.abc import Iterator

from core.errors import AppError
from core.metaclean import Finding

PHOTO_EXTS = (".jpg", ".jpeg", ".png", ".webp")


class PhotoError(AppError):
    """The photo can't be read (it isn't what its name says, or it's cut short)."""


def is_photo(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in PHOTO_EXTS


# ── EXIF (a little TIFF file) ────────────────────────────────────────────────

_IFD0_TAGS = {
    0x010E: ("text", "Description"),
    0x010F: ("device", "Camera make"),
    0x0110: ("device", "Camera model"),
    0x0131: ("software", "Software"),
    0x0132: ("dates", "Date changed"),
    0x013B: ("text", "Artist"),
    0x8298: ("text", "Copyright"),
}
_EXIF_TAGS = {
    0x9003: ("dates", "Date taken"),
    0x9004: ("dates", "Date digitised"),
    0x9286: ("text", "Comment"),
    0xA420: ("device", "Unique picture ID"),
    0xA430: ("text", "Camera owner"),
    0xA431: ("device", "Camera serial number"),
    0xA433: ("device", "Lens make"),
    0xA434: ("device", "Lens model"),
    0xA435: ("device", "Lens serial number"),
}
_EXIF_IFD, _GPS_IFD, _ORIENTATION = 0x8769, 0x8825, 0x0112
_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}  # bytes per value, by type


def _ifd(tiff: bytes, offset: int, order: str) -> dict[int, tuple[int, int, bytes]]:
    """{tag: (type, count, value bytes)} of the IFD at *offset* (bad entries skipped)."""
    out: dict[int, tuple[int, int, bytes]] = {}
    if offset <= 0 or offset + 2 > len(tiff):
        return out
    (n,) = struct.unpack_from(order + "H", tiff, offset)
    for i in range(min(n, 512)):
        at = offset + 2 + i * 12
        if at + 12 > len(tiff):
            break
        tag, kind, count = struct.unpack_from(order + "HHI", tiff, at)
        size = _SIZES.get(kind, 0) * count
        if size <= 4:
            value = tiff[at + 8 : at + 8 + size]
        else:
            (ptr,) = struct.unpack_from(order + "I", tiff, at + 8)
            value = tiff[ptr : ptr + size] if ptr + size <= len(tiff) else b""
        out[tag] = (kind, count, value)
    return out


def _text(kind: int, value: bytes, order: str) -> str:
    if kind == 2:
        return value.split(b"\0")[0].decode("utf-8", "replace").strip()
    if kind == 7:  # UNDEFINED: a comment starts with its character set's name
        body = value[8:] if value[:8].rstrip(b"\0 ").isalpha() else value
        return body.replace(b"\0", b"").decode("utf-8", "replace").strip()
    if kind == 3 and len(value) >= 2:
        return str(struct.unpack_from(order + "H", value)[0])
    return value.hex() if value else ""


def _degrees(value: bytes, order: str) -> float:
    """Three EXIF rationals (degrees, minutes, seconds) as decimal degrees."""
    if len(value) < 24:
        return 0.0
    n = struct.unpack_from(order + "6I", value)
    parts = [a / b if b else 0.0 for a, b in zip(n[::2], n[1::2], strict=True)]
    return parts[0] + parts[1] / 60 + parts[2] / 3600


def _gps(tiff: bytes, offset: int, order: str) -> str:
    gps = _ifd(tiff, offset, order)
    if 2 not in gps or 4 not in gps:
        return "present"
    lat, lon = _degrees(gps[2][2], order), _degrees(gps[4][2], order)
    if gps.get(1, (0, 0, b"N"))[2][:1] == b"S":
        lat = -lat
    if gps.get(3, (0, 0, b"E"))[2][:1] == b"W":
        lon = -lon
    return f"{lat:.5f}, {lon:.5f}"


def read_exif(tiff: bytes, where: str = "EXIF") -> tuple[list[Finding], int]:
    """(findings, orientation 1-8) of an EXIF block (a TIFF file, "Exif\\0\\0" or not)."""
    if tiff.startswith(b"Exif\0\0"):
        tiff = tiff[6:]
    unreadable = [Finding("text", "EXIF block", f"{len(tiff)} bytes", where)], 1
    if tiff[:4] not in (b"II*\0", b"MM\0*"):
        return unreadable
    try:
        return _read_tiff(tiff, where)
    except (struct.error, ValueError):
        return unreadable


def _read_tiff(tiff: bytes, where: str) -> tuple[list[Finding], int]:
    order = "<" if tiff[:2] == b"II" else ">"
    ifd0 = _ifd(tiff, struct.unpack_from(order + "I", tiff, 4)[0], order)
    found: list[Finding] = []
    orientation = 1
    if _ORIENTATION in ifd0:
        orientation = int(_text(3, ifd0[_ORIENTATION][2], order) or 1)
    if _GPS_IFD in ifd0:
        ptr = struct.unpack_from(order + "I", ifd0[_GPS_IFD][2])[0]
        found.append(Finding("location", "GPS location", _gps(tiff, ptr, order), where))
    exif: dict[int, tuple[int, int, bytes]] = {}
    if _EXIF_IFD in ifd0:
        exif = _ifd(tiff, struct.unpack_from(order + "I", ifd0[_EXIF_IFD][2])[0], order)
    for table, ifd in ((_IFD0_TAGS, ifd0), (_EXIF_TAGS, exif)):
        for tag, (category, label) in table.items():
            if tag in ifd and (value := _text(ifd[tag][0], ifd[tag][2], order)):
                found.append(Finding(category, label, value, where))
    return found, orientation if 1 <= orientation <= 8 else 1


def orientation_exif(orientation: int) -> bytes:
    """A TIFF block holding nothing but *orientation* (1-8)."""
    entry = struct.pack(">HHIH2x", _ORIENTATION, 3, 1, orientation)
    return b"MM\0*" + struct.pack(">I", 8) + struct.pack(">H", 1) + entry + struct.pack(">I", 0)


# ── JPEG ─────────────────────────────────────────────────────────────────────

_KEEP_APP = {0xE0: (b"JFIF\0",), 0xE2: (b"ICC_PROFILE\0",), 0xEE: (b"Adobe",)}
_NAMES = {
    0xE1: "EXIF / XMP block",
    0xED: "IPTC captions and keywords",
}


def _jpeg_segments(data: bytes) -> Iterator[tuple[int, bytes, bytes]]:
    """(marker, payload, raw bytes) of each segment up to the picture's end
    (EOI); the coded picture data after each SOS rides with that SOS."""
    if data[:2] != b"\xff\xd8":
        raise PhotoError("This isn't a JPEG photo.")
    i, pictured = 2, False
    while i + 2 <= len(data):
        if data[i] != 0xFF:
            raise PhotoError("The JPEG photo is damaged.")
        marker = data[i + 1]
        if marker == 0xD9:
            yield marker, b"", data[i : i + 2]
            return
        if marker == 0xFF:  # fill byte
            i += 1
            continue
        if i + 4 > len(data):
            break
        (length,) = struct.unpack_from(">H", data, i + 2)
        end = i + 2 + length
        if marker == 0xDA:  # coded data runs to the next marker that isn't a restart
            pictured = True
            while end < len(data) and not (
                data[end] == 0xFF
                and end + 1 < len(data)
                and data[end + 1] not in (0x00, *range(0xD0, 0xD8))
            ):
                end += 1
        yield marker, data[i + 4 : i + 2 + length], data[i:end]
        i = end
    if not pictured:  # a photo missing only its end marker still shows: keep it
        raise PhotoError("The JPEG photo is cut short.")


def _jpeg_keeps(marker: int, payload: bytes) -> bool:
    if marker in _KEEP_APP:
        return payload.startswith(_KEEP_APP[marker])
    return not (0xE0 <= marker <= 0xEF or marker == 0xFE)


def _jpeg_inspect(data: bytes) -> tuple[list[Finding], int]:
    found: list[Finding] = []
    orientation = 1
    for marker, payload, _raw in _jpeg_segments(data):
        if marker == 0xE1 and payload.startswith(b"Exif\0\0"):
            more, orientation = read_exif(payload)
            found += more
        elif marker == 0xE1 and b"ns.adobe.com/xap" in payload[:64]:
            found.append(Finding("text", "XMP data", f"{len(payload)} bytes", "XMP"))
        elif marker == 0xFE:
            text = payload.decode("utf-8", "replace").strip("\0 ")
            found.append(Finding("text", "Comment", text[:200], "JPEG"))
        elif not _jpeg_keeps(marker, payload):
            name = _NAMES.get(marker, f"Application data (APP{marker - 0xE0})")
            found.append(Finding("text", name, f"{len(payload)} bytes", "JPEG"))
    return found, orientation


def _jpeg_clean(data: bytes, orientation: int) -> bytes:
    out = [b"\xff\xd8"]
    pending = orientation != 1  # the way up, in a new EXIF block after the JFIF one
    for marker, payload, raw in _jpeg_segments(data):
        keep = _jpeg_keeps(marker, payload)
        if pending and not (marker == 0xE0 and keep):
            block = b"Exif\0\0" + orientation_exif(orientation)
            out.append(b"\xff\xe1" + struct.pack(">H", len(block) + 2) + block)
            pending = False
        if keep:
            out.append(raw)
    return b"".join(out)


# ── PNG ──────────────────────────────────────────────────────────────────────

_PNG_SIG = b"\x89PNG\r\n\x1a\n"
#: the optional chunks showing the picture needs (critical ones, upper case, always stay)
_PNG_KEEP = frozenset(
    (
        *(b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"iCCP", b"sBIT", b"pHYs", b"bKGD", b"cICP"),
        *(b"mDCV", b"cLLI", b"acTL", b"fcTL", b"fdAT", b"hIST", b"sPLT"),
    )
)


def _png_chunks(data: bytes) -> Iterator[tuple[bytes, bytes, bytes]]:
    if not data.startswith(_PNG_SIG):
        raise PhotoError("This isn't a PNG picture.")
    i = len(_PNG_SIG)
    while i + 12 <= len(data):
        (length,) = struct.unpack_from(">I", data, i)
        kind = data[i + 4 : i + 8]
        yield kind, data[i + 8 : i + 8 + length], data[i : i + 12 + length]
        i += 12 + length
        if kind == b"IEND":
            return
    raise PhotoError("The PNG picture is cut short.")


def _png_text(kind: bytes, body: bytes) -> tuple[str, str]:
    key, _, rest = body.partition(b"\0")
    packed = kind == b"zTXt"
    if kind == b"iTXt":  # flag, method, language\0, translated keyword\0, text
        parts = rest[2:].split(b"\0", 2)
        packed, rest = rest[:1] == b"\1", parts[2] if len(parts) == 3 else b""
    elif packed:
        rest = rest[1:]
    if packed:
        try:
            rest = zlib.decompress(rest)
        except zlib.error:
            rest = b""
    return key.decode("latin-1"), rest.decode("utf-8", "replace").strip()


def _png_time(body: bytes) -> str:
    if len(body) != 7:
        return body.hex()
    y, mo, d, h, mi, sec = struct.unpack(">HBBBBB", body)
    return f"{y}-{mo:02}-{d:02} {h:02}:{mi:02}:{sec:02}"


def _png_inspect(data: bytes) -> tuple[list[Finding], int]:
    found: list[Finding] = []
    orientation = 1
    for kind, body, _raw in _png_chunks(data):
        if kind == b"eXIf":
            more, orientation = read_exif(body)
            found += more
        elif kind in (b"tEXt", b"zTXt", b"iTXt"):
            key, value = _png_text(kind, body)
            category = "software" if key.lower() == "software" else "text"
            found.append(Finding(category, key, value[:200], "PNG text"))
        elif kind == b"tIME":
            found.append(Finding("dates", "Date changed", _png_time(body), "PNG"))
        elif kind[:1].islower() and kind not in _PNG_KEEP:
            found.append(Finding("text", kind.decode("latin-1"), f"{len(body)} bytes", "PNG"))
    return found, orientation


def _png_chunk(kind: bytes, body: bytes) -> bytes:
    crc = zlib.crc32(kind + body) & 0xFFFFFFFF
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)


def _png_clean(data: bytes, orientation: int) -> bytes:
    out = [_PNG_SIG]
    for kind, _body, raw in _png_chunks(data):
        if kind[:1].isupper() or kind in _PNG_KEEP:
            out.append(raw)
        if kind == b"IHDR" and orientation != 1:
            out.append(_png_chunk(b"eXIf", orientation_exif(orientation)))
    return b"".join(out)


# ── WebP ─────────────────────────────────────────────────────────────────────

_WEBP_KEEP = {b"VP8 ", b"VP8L", b"VP8X", b"ALPH", b"ANIM", b"ANMF", b"ICCP"}


def _webp_chunks(data: bytes) -> Iterator[tuple[bytes, bytes]]:
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise PhotoError("This isn't a WebP picture.")
    i = 12
    while i + 8 <= len(data):
        kind = data[i : i + 4]
        (length,) = struct.unpack_from("<I", data, i + 4)
        yield kind, data[i + 8 : i + 8 + length]
        i += 8 + length + (length & 1)


def _webp_inspect(data: bytes) -> tuple[list[Finding], int]:
    found: list[Finding] = []
    orientation = 1
    for kind, body in _webp_chunks(data):
        if kind == b"EXIF":
            more, orientation = read_exif(body)
            found += more
        elif kind == b"XMP ":
            found.append(Finding("text", "XMP data", f"{len(body)} bytes", "XMP"))
        elif kind not in _WEBP_KEEP:
            found.append(Finding("text", kind.decode("latin-1"), f"{len(body)} bytes", "WebP"))
    return found, orientation


def _webp_chunk(kind: bytes, body: bytes) -> bytes:
    return kind + struct.pack("<I", len(body)) + body + (b"\0" if len(body) & 1 else b"")


def _webp_clean(data: bytes, orientation: int) -> bytes:
    chunks = [(k, b) for k, b in _webp_chunks(data) if k in _WEBP_KEEP]
    extended = any(k == b"VP8X" for k, _b in chunks)
    tail = [(b"EXIF", orientation_exif(orientation))] if orientation != 1 and extended else []
    body = b""
    for kind, chunk in [*chunks, *tail]:
        if kind == b"VP8X":  # its flags say which extras follow: no XMP, EXIF only if kept
            flags = (chunk[0] & ~0x0C) | (0x08 if tail else 0)
            chunk = bytes([flags]) + chunk[1:]
        body += _webp_chunk(kind, chunk)
    return b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + body


# ── the two calls ────────────────────────────────────────────────────────────


def _read(path: str) -> tuple[str, bytes]:
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError as exc:
        raise PhotoError(f"The photo can't be read: {exc}") from exc
    if data.startswith(b"\xff\xd8"):
        return "jpeg", data
    if data.startswith(_PNG_SIG):
        return "png", data
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", data
    raise PhotoError("Only JPEG, PNG and WebP photos can be cleaned.")


_INSPECT = {"jpeg": _jpeg_inspect, "png": _png_inspect, "webp": _webp_inspect}
_CLEAN = {"jpeg": _jpeg_clean, "png": _png_clean, "webp": _webp_clean}


def inspect(path: str) -> list[Finding]:
    """Everything personal or identifying in the photo at *path*."""
    kind, data = _read(path)
    return _INSPECT[kind](data)[0]


def clean(src: str, out: str) -> list[str]:
    """Write *src* to *out* without its metadata (the picture's bytes unchanged);
    notes on what was kept."""
    kind, data = _read(src)
    orientation = _INSPECT[kind](data)[1]
    cleaned = _CLEAN[kind](data, orientation)
    try:
        with open(out, "wb") as fh:
            fh.write(cleaned)
    except OSError as exc:
        raise PhotoError(f"The cleaned photo can't be written: {exc}") from exc
    return ["The way up (EXIF orientation) kept."] if orientation != 1 else []
