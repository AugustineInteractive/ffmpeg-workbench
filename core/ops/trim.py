"""
core/ops/trim.py - the Quick Trimmer (gui/pages/cutting/trimmer/): keyframes, the
preview player, and the lossless (stream copy) and frame-exact cuts.
"""

from __future__ import annotations

import bisect
import logging
from collections.abc import Sequence

from core import encoders as enc
from core import ffmpeg as ff
from core.errors import ProcessError

logger = logging.getLogger("crossfader.ops.trim")


def keyframe_at_or_before(path: str, at: float, lookback: float = 30.0) -> float | None:
    """PTS of the last video keyframe at or before *at* seconds (None if the
    probe fails).  Stream copy can only start on a keyframe."""
    window = max(0.0, at - lookback)
    try:
        r = ff.capture(
            [
                ff.ffprobe_path(),
                "-v",
                "error",
                "-read_intervals",
                f"{window:.3f}%{at + 0.05:.3f}",
                "-select_streams",
                "v:0",
                "-skip_frame",
                "nokey",
                "-show_entries",
                "frame=pts_time,best_effort_timestamp_time",
                "-of",
                "csv=p=0",
                path,
            ],
            timeout=30,
        )
    except (ProcessError, OSError, ValueError):
        logger.debug("keyframe_at_or_before: best-effort step failed", exc_info=True)
        return None
    best: float | None = None
    for line in r.stdout.splitlines():
        for part in line.split(","):
            try:
                pts = float(part)
            except ValueError:
                continue
            if pts <= at + 1e-3 and (best is None or pts > best):
                best = pts
            break
    if best is None and window > 0:
        return keyframe_at_or_before(path, at, lookback=lookback * 4) if lookback < 600 else 0.0
    return best if best is not None else 0.0


def keyframes_cmd(path: str) -> list[str]:
    """ffprobe listing every video packet's time and flags (no decoding, so quick)."""
    entries = ["-show_entries", "packet=pts_time,flags", "-of", "csv=p=0"]
    return [ff.ffprobe_path(), "-v", "error", "-select_streams", "v:0", *entries, path]


def parse_keyframes(text: str) -> list[float]:
    """The keyframe times (sorted, each once) in the output of :func:`keyframes_cmd`."""
    found: set[float] = set()
    for line in text.splitlines():
        at, _, flags = line.strip().partition(",")
        if "K" not in flags:
            continue
        try:
            found.add(round(float(at), 6))
        except ValueError:
            continue
    return sorted(found)


def keyframe_times(path: str, timeout: float = 300.0) -> list[float]:
    """Every keyframe of *path*'s video - where a lossless cut can start ([] when
    it can't be read).  Reads the whole file: run it off the UI thread."""
    try:
        r = ff.capture(keyframes_cmd(path), timeout=timeout)
    except (ProcessError, OSError, ValueError):
        logger.debug("keyframe_times: best-effort step failed", exc_info=True)
        return []
    return parse_keyframes(r.stdout)


def nearest_keyframe(times: Sequence[float], at: float) -> float | None:
    """The keyframe in *times* (sorted) closest to *at* - None when there are none."""
    if not times:
        return None
    i = bisect.bisect_left(times, at)
    near = times[max(0, i - 1) : i + 1]
    return min(near, key=lambda k: abs(k - at))


def preview_cmd(src: str, start: float, end: float, title: str) -> list[str]:
    """Play *start*..*end* of *src* on a loop in a small ffplay window."""
    span = ["-ss", str(start), "-i", src, "-t", str(max(0.1, end - start)), "-loop", "0"]
    window = ["-window_title", title, "-x", "800", "-y", "450", "-loglevel", "quiet"]
    return [ff.ffplay_path(), *span, *window]


def copy_cmd(src: str, keyframe: float, end: float, out: str, container: str) -> list[str]:
    """Lossless: seek the input to *keyframe* (so picture and sound both start at
    0; an output-side seek with stream copy left the first second without video)."""
    cut = [ff.ffmpeg_path(), "-y", "-ss", ff.ts(keyframe), "-i", src, "-t", ff.ts(end - keyframe)]
    keep = ["-map", "0:v:0?", "-map", "0:a?", "-c", "copy", "-sn", "-dn"]
    cmd = [*cut, *keep, "-map_metadata", "0", "-map_chapters", "-1"]
    if container in ("mp4", "m4v", "mov"):
        cmd += ["-movflags", "+faststart"]
    return [*cmd, out]


def _h264(container: str, crf: str) -> enc.VideoEncode:
    venc = enc.video("h264", "high", speed="balanced", hw="off", container=container or "mp4")
    if crf.replace(".", "", 1).isdigit():
        venc.set_option("-crf", crf)
    return venc


def fades(length: float, fade: float) -> tuple[str, str]:
    """(video, audio) filters fading *length* seconds in from and out to black /
    silence over *fade* seconds ("" for none)."""
    if fade <= 0:
        return "", ""
    f = min(fade, length / 2)
    out_at = max(0.0, length - f)
    return (
        f"fade=t=in:st=0:d={f:.3f},fade=t=out:st={out_at:.3f}:d={f:.3f}",
        f"afade=t=in:st=0:d={f:.3f},afade=t=out:st={out_at:.3f}:d={f:.3f}",
    )


def encode_cmd(
    src: str,
    start: float,
    end: float,
    out: str,
    container: str,
    crf: str,
    *,
    has_audio: bool,
    fade: float = 0.0,
) -> list[str]:
    """Frame-exact: H.264 at *crf* (the encoder's default if *crf* isn't a
    number), fading in and out over *fade* seconds when asked."""
    venc = _h264(container, crf)
    audio = enc.audio("aac", "192k", container=container or "mp4") if has_audio else []
    cut = [ff.ffmpeg_path(), "-y", "-ss", ff.ts(start), "-i", src, "-t", ff.ts(end - start)]
    streams = ["-map", "0:v:0", "-map", "0:a?", "-sn", "-dn"]
    vf, af = fades(end - start, fade)
    filters = (["-vf", vf] if vf else []) + (["-af", af] if af and has_audio else [])
    tail = [*venc.args, *audio, "-map_metadata", "0", "-map_chapters", "-1", out]
    return [*cut, *streams, *filters, *tail]


def cut_out_cmd(
    src: str,
    cut: tuple[float, float],
    total: float,
    out: str,
    container: str,
    crf: str,
    *,
    has_audio: bool,
    fade: float = 0.0,
) -> tuple[list[str], float]:
    """Everything except the *cut* (start, end), frame-exact in H.264: the parts before
    and after joined, with a dip to black (and silence) of *fade* seconds at
    the join - or just a few milliseconds of sound fade, so it never clicks.
    Returns the command and the new length."""
    start, end = cut
    parts = [(0.0, start)] if start > 0.04 else []
    parts += [(end, total)] if total - end > 0.04 else []
    if not parts:
        raise ValueError("Cutting that out would leave nothing.")
    graph: list[str] = []
    joined = ""
    for i, (a, b) in enumerate(parts):
        f = min(fade, (b - a) / 2)
        click = max(0.0, b - a - 0.01)
        vfade, afade = "", f",afade=t=in:d=0.01,afade=t=out:st={click:.3f}:d=0.01"
        if f > 0 and len(parts) == 2:  # dip to black at the join only
            vfade = (
                f",fade=t=out:st={b - a - f:.3f}:d={f:.3f}" if i == 0 else f",fade=t=in:d={f:.3f}"
            )
            afade = (
                f",afade=t=out:st={b - a - f:.3f}:d={f:.3f}" if i == 0 else f",afade=t=in:d={f:.3f}"
            )
        graph.append(f"[0:v:0]trim={a:.3f}:{b:.3f},setpts=PTS-STARTPTS{vfade}[v{i}]")
        if has_audio:
            graph.append(f"[0:a:0]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS{afade}[a{i}]")
        joined += f"[v{i}]" + (f"[a{i}]" if has_audio else "")
    n = len(parts)
    graph.append(f"{joined}concat=n={n}:v=1:a={int(has_audio)}[v]" + ("[a]" if has_audio else ""))
    venc = _h264(container, crf)
    audio = enc.audio("aac", "192k", container=container or "mp4") if has_audio else []
    maps = ["-map", "[v]"] + (["-map", "[a]"] if has_audio else [])
    cmd = [ff.ffmpeg_path(), "-y", "-i", src, "-filter_complex", ";".join(graph), *maps]
    cmd += [*venc.args, *audio, "-map_metadata", "0", "-map_chapters", "-1", out]
    return cmd, sum(b - a for a, b in parts)
