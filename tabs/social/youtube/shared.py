"""What every part of the Video Downloader page uses: helpers and constants."""

from __future__ import annotations

import os
import re
import tkinter as tk

from core.i18n import Labels
from core.ops import youtube as yto
from core.scaling import px
from core.timecode import Timecode
from tabs.base_tab import CLR, UI_FONT

# ─────────────────────────────────────────────────────────────────────────────
#  Module-level helpers
# ─────────────────────────────────────────────────────────────────────────────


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


def labeled_entry(
    parent_row: tk.Misc, lbl: str, var: tk.StringVar, width: int = 32, show: str | None = None
) -> tk.Frame:
    """A right-aligned label and a flat entry on their own row (returned)."""
    r = tk.Frame(parent_row, bg=CLR["bg"])
    r.pack(fill="x", pady=px(3))
    tk.Label(
        r, text=lbl, font=(UI_FONT, 9), width=14, anchor="e", bg=CLR["bg"], fg=CLR["fgdim"]
    ).pack(side="left")
    tk.Entry(
        r,
        textvariable=var,
        width=width,
        relief="flat",
        font=(UI_FONT, 9),
        bg=CLR["input_bg"],
        fg=CLR["input_fg"],
        insertbackground=CLR["accent"],
        highlightthickness=px(1),
        highlightbackground=CLR["border"],
        highlightcolor=CLR["accent"],
        show=show or "",
    ).pack(side="left", padx=px(6))
    return r
