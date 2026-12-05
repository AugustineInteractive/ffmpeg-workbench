"""
core/timeline_media.py - what the Timeline Editor's tracks show inside a clip:
the sound's peaks (a waveform) and small pictures from along a video.

Both are read once per file, in the background, and are cheap: the peaks from
the sound at a low sample rate, the pictures by quick seeks to a handful of
moments rather than by decoding the whole video.
"""

from __future__ import annotations

import array

from core import ffmpeg as ff
from core import proc

PEAKS_PER_SECOND = 20  # one level per 50 ms of the source
THUMBS = 16  # pictures from along a video, at most
_RATE = 1000  # the sound is read at this many samples a second


def peaks(path: str, timeout: float = 300) -> list[float]:
    """The loudest level (0..1) in every 1/PEAKS_PER_SECOND s of *path*'s
    first sound track (empty when it has none)."""
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-v", "error", "-i", path]
    cmd += ["-map", "0:a:0", "-vn", "-sn", "-af", f"aformat=channel_layouts=mono,aresample={_RATE}"]
    cmd += ["-f", "f32le", "-"]
    try:
        r = proc.run(cmd, timeout=timeout, text=False)
    except proc.ProcessError:
        return []
    if r.returncode != 0 or not r.stdout:
        return []
    data = array.array("f")
    data.frombytes(r.stdout[: len(r.stdout) // 4 * 4])
    step = _RATE // PEAKS_PER_SECOND
    out: list[float] = []
    for i in range(0, len(data), step):
        block = data[i : i + step]
        out.append(min(1.0, max(max(block), -min(block))))
    return out


def thumbnails(
    path: str, duration: float, height: int, count: int = THUMBS
) -> list[tuple[float, bytes]]:
    """Small PNG pictures (*height* pixels high) from along *path*:
    [(source time, png bytes)], *count* at most, spread over *duration* seconds.
    A still picture gives one."""
    times = [0.0] if duration <= 0 else [duration * (i + 0.5) / count for i in range(count)]
    out: list[tuple[float, bytes]] = []
    for t in times:
        png = ff.grab_frame_png(path, t, height=height, timeout=20)
        if png:
            out.append((t, png))
    return out
