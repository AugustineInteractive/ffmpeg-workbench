"""What the Cutting Room's Qt tests share: test clips made on the spot, and the
colour of a frame of a result."""

from __future__ import annotations

import subprocess

from core import ffmpeg as ff


def halves(path: object, left: str = "red", right: str = "blue", seconds: int = 2) -> str:
    """A 640x360 clip: one colour on the left half, another on the right."""
    ff.check(
        [ff.ffmpeg_path(), "-y",
         "-f", "lavfi", "-i", f"color=c={left}:s=320x360:r=25:d={seconds}",
         "-f", "lavfi", "-i", f"color=c={right}:s=320x360:r=25:d={seconds}",
         "-filter_complex", "[0:v][1:v]hstack,format=yuv420p",
         "-c:v", "libx264", "-preset", "ultrafast", str(path)]
    )  # fmt: skip
    return str(path)


def mean_rgb(path: str, at: float | None = 0.5) -> tuple[int, ...]:
    """The average colour of the frame at *at* s (None: a picture), as (r, g, b)."""
    seek = ["-ss", str(at)] if at is not None else []
    res = subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", *seek, "-i", path, "-frames:v", "1",
         "-vf", "scale=4:4:flags=area,format=rgb24", "-f", "rawvideo", "-"],
        capture_output=True, check=True, timeout=60,
    )  # fmt: skip
    assert len(res.stdout) == 4 * 4 * 3, path
    return tuple(round(sum(res.stdout[c::3]) / 16) for c in range(3))


def two_scenes(path: object) -> str:
    """A 4 s clip: 2 s of red, then 2 s of blue (one cut)."""
    ff.check(
        [ff.ffmpeg_path(), "-y",
         "-f", "lavfi", "-i", "color=c=red:s=320x180:r=25:d=2",
         "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=25:d=2",
         "-filter_complex", "[0][1]concat=n=2:v=1:a=0,format=yuv420p[v]",
         "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast", str(path)]
    )  # fmt: skip
    return str(path)
