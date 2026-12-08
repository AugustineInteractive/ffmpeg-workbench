"""
core/ops/subtitles.py - subtitle tracks added to a video as they are (soft
subtitles, switchable in the player): Auto Subtitles (gui/pages/social/auto_subs/);
and subtitles burnt into the picture: the Hard-Subber's style and its UTF-8
copy of the file (gui/pages/social/hard_subber.py).
"""

from __future__ import annotations

import contextlib
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from core import ass
from core import ffmpeg as ff

logger = logging.getLogger("crossfader.ops.subtitles")

SOFT_SUB_CODEC = {  # container -> the subtitle codec it holds
    "mp4": "mov_text",
    "m4v": "mov_text",
    "mov": "mov_text",
    "mkv": "srt",
    "webm": "webvtt",
}


def add_track_cmd(src: str, subs: str, out: str, language: str, *, after: int) -> list[str]:
    """*src* (all copied) with *subs* added as the default subtitle track, after
    its *after* existing ones; a container without text subtitles gets SRT (MKV)."""
    container = os.path.splitext(out)[1].lstrip(".").lower()
    codec = SOFT_SUB_CODEC.get(container, "srt")
    n = after
    cmd = [ff.ffmpeg_path(), "-y", "-i", src, "-i", subs, "-map", "0", "-map", "1:0", "-c", "copy"]
    cmd += [
        f"-c:s:{n}",
        codec,
        f"-metadata:s:s:{n}",
        f"language={language}",
        f"-disposition:s:{n}",
        "default",
    ]
    return [*cmd, out]


# ── Burnt-in subtitles ───────────────────────────────────────────────────────

#: where burnt-in subtitles go: key -> (label, ASS alignment)
POSITIONS = {
    "bottom": ("Bottom centre", 2),
    "top": ("Top centre", 8),
    "middle": ("Middle", 5),
    "bottom_left": ("Bottom left", 1),
    "bottom_right": ("Bottom right", 3),
}


@dataclass(frozen=True, slots=True)
class Decoded:
    """A subtitle file's text, and how to write it back the same way."""

    text: str
    encoding: str  # a Python codec name
    bom: bool = False


def decode_subtitle_bytes(raw: bytes) -> Decoded:
    """*raw* as text: a BOM's encoding, else UTF-8, else a best guess (charset
    normaliser, when installed), else Windows-1252 (Latin-1 for bytes it lacks)."""
    if raw.startswith(b"\xef\xbb\xbf"):
        with contextlib.suppress(UnicodeDecodeError):
            return Decoded(raw[3:].decode("utf-8"), "utf-8", True)
    for bom, enc in ((b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be")):
        if raw.startswith(bom):
            with contextlib.suppress(UnicodeDecodeError):
                return Decoded(raw[2:].decode(enc), enc, True)
    if len(raw) >= 4 and raw[1] == 0 and raw[3] == 0 and raw[0] and raw[2]:
        with contextlib.suppress(UnicodeDecodeError):
            return Decoded(raw.decode("utf-16-le"), "utf-16-le")
    with contextlib.suppress(UnicodeDecodeError):
        return Decoded(raw.decode("utf-8"), "utf-8")
    try:
        guess = _guess_text(raw)
    except (ImportError, UnicodeError, ValueError, LookupError):  # ImportError: not installed
        logger.debug("decode_subtitle_bytes: best-effort step failed", exc_info=True)
        guess = None
    if guess is not None:
        return Decoded(*guess)
    try:
        return Decoded(raw.decode("cp1252"), "cp1252")
    except UnicodeDecodeError:
        return Decoded(raw.decode("latin-1"), "latin-1")


def to_utf8_copy(path: str, folder: str) -> str:
    """Copy a subtitle file into *folder* as UTF-8 with a safe name."""
    text = decode_subtitle_bytes(Path(path).read_bytes()).text
    ext = os.path.splitext(path)[1].lower() or ".srt"
    out = os.path.join(folder, f"subs{ext}")
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text.replace("\r\n", "\n"))
    return out


def force_style(
    *,
    font: str,
    size: int,
    colour: str,
    outline_colour: str,
    outline: float,
    box: bool,
    position: str,
    margin: int,
) -> str:
    align = POSITIONS.get(position, POSITIONS["bottom"])[1]
    parts = [
        f"FontName={font}",
        f"FontSize={size}",
        f"PrimaryColour={ass.colour(colour)}",
        f"OutlineColour={ass.colour(outline_colour)}",
        f"Alignment={align}",
        f"MarginV={margin}",
        "Bold=0",
    ]
    if box:
        parts += [
            "BorderStyle=3",
            f"Outline={max(1.0, outline):g}",
            "Shadow=0",
            f"BackColour={ass.colour(outline_colour, 0.35)}",
        ]
    else:
        parts += [
            "BorderStyle=1",
            f"Outline={outline:g}",
            "Shadow=1",
            f"BackColour={ass.colour('#000000', 0.5)}",
        ]
    return ",".join(parts)


#: the furthest subtitles may be moved (a typo beyond this is refused)
MAX_SHIFT = 3600.0


def shifted(burn: str, shift: float) -> str:
    """The *burn* filter (subtitles=...) with the subtitles shown *shift* seconds
    later (earlier when negative): the picture's clock is moved for the burn
    and moved back after it, so the video itself keeps its timing."""
    if abs(shift) < 0.0005:
        return burn
    return f"setpts=PTS{-shift:+.3f}/TB,{burn},setpts=PTS{shift:+.3f}/TB"


def _guess_text(raw: bytes) -> tuple[str, str] | None:
    """*raw* decoded by charset_normalizer's best guess, and that guess's
    encoding - if it is installed."""
    import importlib

    from_bytes = importlib.import_module("charset_normalizer").from_bytes  # optional
    best = from_bytes(raw).best()
    return (str(best), str(best.encoding)) if best is not None else None
