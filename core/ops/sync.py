"""
core/ops/sync.py - Audio Sync (gui/pages/audio/sync.py): one sound track moved earlier
or later against the picture, copied (by input offset) or re-encoded (exact),
and - re-encoded - stretched or squeezed to cancel a drift that grows over time.
"""

from __future__ import annotations

import os

from core import encoders as enc
from core import ffmpeg as ff


def lossless_cmd(src: str, out: str, offset: float, track: int, n_audio: int) -> list[str]:
    """Shift audio track *track* by *offset* seconds; other tracks untouched."""
    cmd = [
        ff.ffmpeg_path(),
        "-y",
        "-i",
        src,
        "-itsoffset",
        f"{offset:.3f}",
        "-i",
        src,
        "-map",
        "0:v?",
    ]
    for i in range(n_audio):
        cmd += ["-map", f"{1 if i == track else 0}:a:{i}"]
    cmd += ["-map", "0:s?", "-c", "copy", "-map_metadata", "0"]
    if out.lower().endswith((".mp4", ".mov", ".m4v")):
        cmd += ["-movflags", "+faststart"]
    return [*cmd, out]


def drift_tempo(duration: float, drift: float) -> float:
    """How much faster the sound must play when it ends up *drift* seconds later
    (negative: earlier) by the end of *duration* seconds than at the start."""
    if duration <= 0:
        raise ValueError("The video's length is unknown, so a drift can't be fixed.")
    tempo = (duration + drift) / duration
    if not 0.5 <= tempo <= 2.0:
        raise ValueError("That drift is too big for the video's length.")
    return tempo


def reencode_filter(offset: float, tempo: float = 1.0) -> str:
    """Delay the sound (*offset* > 0) or skip into it, then play it *tempo*
    times as fast (pitch kept) - the stretch anchored at the video's start."""
    if offset >= 0:
        shift = f"adelay=delays={round(offset * 1000)}:all=1"
    else:
        shift = f"atrim=start={-offset:.3f},asetpts=PTS-STARTPTS"
    return shift + (f",atempo={tempo:.6f}" if abs(tempo - 1.0) > 1e-9 else "")


def reencode_cmd(
    src: str, out: str, offset: float, track: int, duration: float, drift: float = 0.0
) -> list[str]:
    """Exact: the picture copied, track *track* shifted (and its *drift* by the
    end cancelled) and re-encoded, as long as the video."""
    tempo = drift_tempo(duration, drift) if drift else 1.0
    container = os.path.splitext(out)[1].lstrip(".").lower() or "mp4"
    cmd = [
        ff.ffmpeg_path(),
        "-y",
        "-i",
        src,
        "-map",
        "0:v?",
        "-c:v",
        "copy",
        "-map",
        f"0:a:{track}",
    ]
    cmd += ["-af", reencode_filter(offset, tempo) + ",apad", "-t", f"{duration:.3f}"]
    return [*cmd, *enc.default_audio(container), out]
