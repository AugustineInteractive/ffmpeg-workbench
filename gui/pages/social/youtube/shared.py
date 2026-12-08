"""gui/pages/social/youtube/shared.py - what every part of the Video Downloader
page uses: the choices it offers, how a video's qualities are listed, helpers."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from typing import Any

from core.i18n import Labels
from core.ops import youtube as yto
from core.timecode import Timecode

#: (message, tag) into the page's log; a tag of "" is a plain line
Say = Callable[[str, str], object]


def fmt_dur(seconds: float) -> str:
    return f"{Timecode.of(seconds):H.0}"


X264_PRESETS = [
    "ultrafast",
    "superfast",
    "veryfast",
    "faster",
    "fast",
    "medium",
    "slow",
    "slower",
    "veryslow",
]

#: the first two Quality rows (code, yt-dlp format); short names, so the list
#: can be read - what each one means shows under it once chosen
TOP_CHOICES = (("share", yto.SHARE), ("best", yto.BEST))
TOP_LABELS = Labels(
    "youtube.top_quality",
    {"share": "⭐ Best for sharing (H.264 + AAC)", "best": "Highest quality (AV1 / VP9)"},
)
QUALITY_NOTES = Labels(
    "youtube.quality_notes",
    {
        "share": "Plays and posts everywhere: phones, TVs, editors, X/Twitter.",
        "best": "The best picture the site has, often AV1 or VP9 with Opus sound. "
        "Some sites, phones and editors can't play it.",
        "stream": "This exact picture, with the best sound added.",
        "audio": "Sound only: the best sound is downloaded and saved as {fmt}. "
        "Its quality, cover picture and tags are on the Audio Only page.",
    },
)

#: what the download is saved as: a video container, or sound only
VIDEO_TYPES = ("mp4", "mkv", "webm", "mov")
AUDIO_TYPES = ("mp3", "m4a", "opus", "flac", "wav", "aac")
SAVE_AS = Labels(
    "youtube.save_as_types",
    {
        "mp4": "MP4 video (plays everywhere)",
        "mkv": "MKV video",
        "webm": "WebM video",
        "mov": "MOV video",
        "mp3": "MP3 - sound only",
        "m4a": "M4A - sound only",
        "opus": "Opus - sound only",
        "flac": "FLAC - sound only, lossless",
        "wav": "WAV - sound only, uncompressed",
        "aac": "AAC - sound only",
    },
)

#: yt-dlp's codec names, as people know them
CODEC_NAMES = {
    "avc1": "H.264",
    "h264": "H.264",
    "vp9": "VP9",
    "vp09": "VP9",
    "av01": "AV1",
    "hev1": "H.265",
    "hvc1": "H.265",
    "hevc": "H.265",
}

#: the format list's filter (radio value -> what it shows); numbers are heights
FORMAT_FILTERS = Labels(
    "youtube.filters",
    {
        "all": "All",
        "2160": "4K",
        "1080": "1080p",
        "720": "720p",
        "480": "480p",
        "audio": "Sound only",
    },
)

DL_PROGRESS_RE = re.compile(
    r"\[download\]\s+([\d.]+)%\s+of\s+~?\s*([\d.]+\s*\S+)\s+at\s+(\S+)\s+ETA\s+(\S+)"
)
FFMPEG_TIME_RE = re.compile(r"time=(\d+):(\d+):([\d.]+)")


def history_file() -> str:
    """The download history, with the app's other settings."""
    from core.paths import config_dir

    return os.path.join(config_dir(), "download_history.json")


def downloads_folder() -> str:
    return os.path.join(os.path.expanduser("~"), "Downloads")


def format_rows(formats: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """The Quality list for a video's *formats*: (label, yt-dlp format) - the two
    top choices, then each height / frame rate / codec once, highest first."""
    vfmts = sorted(
        [f for f in formats if (f.get("vcodec") or "none") != "none" and f.get("height")],
        key=lambda f: (f.get("height", 0), f.get("fps") or 0),
        reverse=True,
    )
    rows = [(TOP_LABELS[code], fmt) for code, fmt in TOP_CHOICES]
    seen: set[tuple[int, int, str]] = set()
    for f in vfmts:
        h = f.get("height", 0)
        fps = int(f.get("fps") or 0)
        vc = (f.get("vcodec") or "?").split(".")[0]
        if (h, fps, vc) in seen:
            continue
        seen.add((h, fps, vc))
        fid = f.get("format_id", "?")
        ac = f.get("acodec") or "none"
        fs = f.get("filesize") or f.get("filesize_approx")
        fps_s = f"  {fps}fps" if fps else ""
        size_s = f"  ~{fs / 1_000_000:.0f} MB" if fs else ""
        label = f"{h}p{fps_s}  ·  {CODEC_NAMES.get(vc, vc)}{size_s}"
        rows.append((label, fid if ac and ac != "none" else yto.with_audio(fid, vc)))
    return rows
