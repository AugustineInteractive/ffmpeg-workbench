"""
core/ops/highlight_reel.py - Auto Highlights' reel: the chosen highlights of a
video joined into one video, in the order they happen, each dipping to black
(and silence) at its ends so the jumps between them read as edits.

Pure: values in, one FFmpeg command out.  Each highlight is its own input,
seeked to (fast even in a long film); one pass joins them.  (No NumPy here,
unlike core/ops/highlights.py: the reel needs no Vision pack.)
"""

from __future__ import annotations

from collections.abc import Sequence

from core import encoders as enc
from core import ffmpeg as ff
from core.ops.trim import fades

#: the dip to black at each end of a highlight (seconds)
DIP = 0.3


def reel_order(spans: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """The highlights in the order they happen, any that overlap merged."""
    out: list[tuple[float, float]] = []
    for a, b in sorted((a, b) for a, b in spans if b > a):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def reel_cmd(
    src: str,
    spans: Sequence[tuple[float, float]],
    out: str,
    *,
    has_audio: bool,
    dip: float = DIP,
) -> tuple[list[str], float]:
    """(the command, the reel's length): *spans* (start, end) of *src* joined
    in time order as H.264 (+ AAC) in *out*.  ValueError when none is left."""
    parts = reel_order(spans)
    if not parts:
        raise ValueError("Choose at least one highlight for the reel.")
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-y"]
    graph: list[str] = []
    joined = ""
    for i, (a, b) in enumerate(parts):
        cmd += ["-ss", ff.ts(a), "-t", ff.ts(b - a), "-i", src]
        vf, af = fades(b - a, dip)
        graph.append(f"[{i}:v:0]setpts=PTS-STARTPTS,format=yuv420p,{vf}[v{i}]")
        if has_audio:
            graph.append(f"[{i}:a:0]asetpts=PTS-STARTPTS,aresample=48000,{af}[a{i}]")
        joined += f"[v{i}]" + (f"[a{i}]" if has_audio else "")
    n = len(parts)
    graph.append(f"{joined}concat=n={n}:v=1:a={int(has_audio)}[v]" + ("[a]" if has_audio else ""))
    venc = enc.video("h264", "high", speed="balanced", hw="off", container="mp4")
    audio = ["-map", "[a]", *enc.audio("aac", "192k", container="mp4")] if has_audio else ["-an"]
    cmd += ["-filter_complex", ";".join(graph), "-map", "[v]", *audio, *venc.args]
    total = sum(b - a for a, b in parts)
    return [*cmd, "-movflags", "+faststart", out], round(total, 3)
