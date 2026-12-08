"""
core/ops/loudness.py - command builders for gui/pages/audio/loudness.py (the
measuring and the filter itself are core/loudness.py).

Pure functions: values in, FFmpeg arguments out - no widgets, no window.
"""

from __future__ import annotations

import os
from collections.abc import Sequence

from core import ffmpeg as ff
from core.ops.shared import AUDIO_ONLY_EXTS, audio_encoder_args

#: file types that hold one sound track only
ONE_TRACK_EXTS = (".mp3", ".wav", ".flac", ".aac", ".aiff", ".aif", ".opus")


def holds_several_tracks(out: str) -> bool:
    """True when a file of *out*'s type can keep more than one sound track."""
    return os.path.splitext(out)[1].lower() not in ONE_TRACK_EXTS


def all_tracks_graph(filters: Sequence[str]) -> str:
    """Sound track *n* of input 0 through ``filters[n]`` -> ``[a<n>]``."""
    return ";".join(f"[0:a:{n}]{af}[a{n}]" for n, af in enumerate(filters))


def all_tracks_cmd(src: str, filters: Sequence[str], out: str, has_video: bool) -> list[str]:
    """*src* with every sound track through its own filter (``filters[n]`` for
    track *n*), each keeping its language and title; the picture and subtitles
    are copied where *out*'s type can hold them."""
    ext = os.path.splitext(out)[1].lower()
    has_video = has_video and ext not in AUDIO_ONLY_EXTS
    cmd = [ff.ffmpeg_path(), "-y", "-i", src, "-filter_complex", all_tracks_graph(filters)]
    if has_video:
        cmd += ["-map", "0:v?", "-c:v", "copy"]
    for n in range(len(filters)):
        cmd += ["-map", f"[a{n}]", f"-map_metadata:s:a:{n}", f"0:s:a:{n}"]
    cmd += audio_encoder_args(out)
    if has_video and ext == ".mkv":
        cmd += ["-map", "0:s?", "-c:s", "copy"]
    if ext in (".mp4", ".mov", ".m4v"):
        cmd += ["-movflags", "+faststart"]
    return [*cmd, out]
