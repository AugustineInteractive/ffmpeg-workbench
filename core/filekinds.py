"""
core/filekinds.py - the kinds of file the app opens, by extension.

What counts as a video, a sound, a picture, subtitles, a LUT...; the label a
file dialog shows for each kind; the kind of a file by its name; and the folder
each kind of file was last opened from (so the next dialog starts there).
Used by the window's file dialogs and by drop routing; no GUI here.
"""

from __future__ import annotations

import os
from collections.abc import Sequence

from core import settings
from core.i18n import t_or

VIDEO_EXTS = (
    "mp4",
    "mov",
    "mkv",
    "avi",
    "webm",
    "m4v",
    "wmv",
    "flv",
    "mpg",
    "mpeg",
    "ts",
    "mts",
    "m2ts",
    "3gp",
    "ogv",
    "vob",
    "mxf",
    "gif",
    "y4m",
)
AUDIO_EXTS = (
    "mp3",
    "wav",
    "flac",
    "aac",
    "m4a",
    "ogg",
    "oga",
    "opus",
    "wma",
    "aif",
    "aiff",
    "alac",
    "ac3",
    "eac3",
    "mka",
    "caf",
    "amr",
)
IMAGE_EXTS = ("png", "jpg", "jpeg", "bmp", "webp", "tif", "tiff", "gif", "avif", "heic")
SUB_EXTS = ("srt", "ass", "ssa", "vtt", "sub", "sbv", "lrc")
LUT_EXTS = ("cube", "3dl", "dat", "m3d", "csp", "png", "tif", "tiff")
MIDI_EXTS = ("mid", "midi")
SOUNDFONT_EXTS = ("sf2", "sf3")
FONT_EXTS = ("ttf", "otf")
PRESET_EXTS = ("json",)

KINDS: dict[str, tuple[str, tuple[str, ...]]] = {
    "video": ("Video files", VIDEO_EXTS),
    "audio": ("Audio files", AUDIO_EXTS),
    "media": ("Media files", VIDEO_EXTS + AUDIO_EXTS),
    "media_photos": (
        "Media files and photos",
        VIDEO_EXTS + AUDIO_EXTS + ("jpg", "jpeg", "png", "webp"),
    ),
    "image": ("Images", IMAGE_EXTS),
    "visual": ("Videos and images", VIDEO_EXTS + IMAGE_EXTS),
    "subtitle": (t_or("dialogs.subtitles", "Subtitles"), SUB_EXTS),
    "subtitle_source": ("Subtitles and videos", SUB_EXTS + VIDEO_EXTS),
    "lut": ("LUT files", LUT_EXTS),
    "midi": ("MIDI files", MIDI_EXTS),
    "soundfont": ("SoundFonts", SOUNDFONT_EXTS),
    "font": ("Fonts", FONT_EXTS),
    "preset": ("Presets", PRESET_EXTS),
    "recipe": ("Recipes", ("json",)),
    "custom_tab": ("Custom tabs", ("ffwtab",)),
    "job": ("Job files", ("ffwjob", "json")),
    "queue": (t_or("dialogs.queues", "Saved queues"), ("json",)),
    "text": ("Text files", ("txt",)),
    "edl": ("Edit decision lists", ("edl",)),
    "timeline": (t_or("timeline.projects", "Timeline projects"), ("ffwtl",)),
    "any": ("All files", ()),
}


def kind_of(path: str) -> str:
    """What a file is by its extension: "video", "audio", "image", "subtitle",
    "text" or "other" (for sorting dropped files)."""
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    for kind, exts in (
        ("video", VIDEO_EXTS),
        ("audio", AUDIO_EXTS),
        ("image", IMAGE_EXTS),
        ("subtitle", SUB_EXTS),
        ("text", ("txt", "md")),
    ):
        if ext in exts:
            return kind
    return "other"


def is_kind(path: str, kind: str) -> bool:
    """*path*'s extension is one *kind* takes ("any" takes everything)."""
    if kind == "any":
        return True
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    return ext in KINDS.get(kind, ("", ()))[1]


def label(kind: str) -> str:
    return KINDS.get(kind, KINDS["any"])[0]


def extensions(kind: str) -> tuple[str, ...]:
    return KINDS.get(kind, KINDS["any"])[1]


def name_filters(kind: str = "media", extra: Sequence[str] = ()) -> list[str]:
    """Qt's file dialog filters: ``["Video files (*.mp4 *.mov ...)", "All files (*)"]``."""
    out: list[str] = []
    for k in (kind, *extra):
        exts = extensions(k)
        if exts:
            out.append(f"{label(k)} (" + " ".join(f"*.{e}" for e in exts) + ")")
    out.append(t_or("dialogs.all_files", "All files") + " (*)")
    return out


def last_dir(kind: str) -> str:
    """The folder a *kind* of file was last opened from (else the home folder)."""
    d = settings.get(f"last_dir.{kind}", "") or settings.get("last_dir.any", "")
    if isinstance(d, str) and d and os.path.isdir(d):
        return d
    return os.path.expanduser("~")


def remember(kind: str, path: str) -> None:
    """*path* was chosen: the next dialog for *kind* starts in its folder."""
    if not path:
        return
    folder = path if os.path.isdir(path) else os.path.dirname(path)
    settings.update({f"last_dir.{kind}": folder, "last_dir.any": folder})
