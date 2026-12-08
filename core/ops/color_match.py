"""
core/ops/color_match.py - Colour Match (gui/pages/visuals/color_match.py): each RGB
channel's mean and spread measured on sampled frames of two videos, and a lutrgb
that moves one towards the other.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from enum import StrEnum

from core import ffmpeg as ff
from core import filters as fl

Stats = dict[str, tuple[float, float]]  # channel ("R", "G", "B") -> (mean, standard deviation)
Histograms = dict[str, tuple[int, ...]]  # channel -> how many pixels have each value 0..255


class Method(StrEnum):
    """How one clip's colours are moved towards the other's."""

    SPREAD = "spread"  # each channel's average and spread (gentle, the classic transfer)
    HISTOGRAM = "histogram"  # each channel's whole distribution: shadows to highlights


@dataclass(frozen=True, slots=True)
class Analysis:
    """What was measured of one file: its channels' statistics and histograms."""

    stats: Stats
    hist: Histograms


_SQ = [i * i for i in range(256)]
_SAMPLE_W, _SAMPLE_H = 160, 90


def sample_times(info: ff.MediaInfo, count: int = 10) -> list[float]:
    if info.is_image or info.duration <= 0.2:
        return [0.0]
    d = info.duration
    count = max(1, min(count, int(d * 4) or 1))
    if count == 1:
        return [d / 2]
    return [d * (0.08 + 0.84 * i / (count - 1)) for i in range(count)]


def frame_cmd(path: str, at: float) -> list[str]:
    """One small RGB frame at *at* seconds, raw, to stdout."""
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-loglevel", "error"]
    cmd += ["-ss", ff.ts(at)] if at > 0 else []
    small = f"scale={_SAMPLE_W}:{_SAMPLE_H}:flags=area,format=rgb24"
    return [*cmd, "-i", path, "-frames:v", "1", "-an", "-sn", "-vf", small, "-f", "rawvideo", "-"]


def _sampled_pixels(path: str, count: int) -> bytes:
    """The RGB bytes of *count* small frames spread through *path*.

    Raises RuntimeError when no frame could be decoded."""
    info = ff.probe(path)
    raw = bytearray()
    for at in sample_times(info, count):
        cmd = frame_cmd(path, at)
        r = ff.capture(cmd, timeout=60, text=False)
        frame = r.stdout or b""
        if r.returncode == 0 and len(frame) == _SAMPLE_W * _SAMPLE_H * 3:
            raw += frame
    if not raw:
        raise RuntimeError(f"Could not decode any frames from {path}")
    return bytes(raw)


def rgb_stats(path: str, count: int = 10) -> Stats:
    """{'R': (mean, std), 'G': ..., 'B': ...} over *count* sampled frames.

    Raises RuntimeError when no frame could be decoded."""
    return _stats_of(_sampled_pixels(path, count))


def analyse(path: str, count: int = 10) -> Analysis:
    """Both measurements of *path* from one set of sampled frames."""
    data = _sampled_pixels(path, count)
    return Analysis(_stats_of(data), _histograms_of(data))


def _histograms_of(data: bytes) -> Histograms:
    out: Histograms = {}
    for i, ch in enumerate("RGB"):
        counts = [0] * 256
        for v in data[i::3]:
            counts[v] += 1
        out[ch] = tuple(counts)
    return out


def _stats_of(data: bytes) -> Stats:
    out: Stats = {}
    for i, ch in enumerate("RGB"):
        chan = data[i::3]
        n = len(chan)
        mean = sum(chan) / n
        var = max(sum(map(_SQ.__getitem__, chan)) / n - mean * mean, 0.0)
        out[ch] = (mean, var**0.5)
    return out


def build_filter(
    src: Stats, ref: Stats, *, strength: float = 1.0, channels: str = "RGB", contrast: bool = True
) -> str:
    """lutrgb chain moving *src* statistics towards *ref* ('' if nothing to do)."""
    parts: list[str] = []
    for ch in "RGB":
        if ch not in channels:
            continue
        sm, ss = src[ch]
        rm, rs = ref[ch]
        k = min(max(rs / max(ss, 1.0), 0.25), 4.0) if contrast else 1.0
        expr = f"clip(val+{strength:.3f}*((val-{sm:.2f})*{k:.4f}+{rm:.2f}-val),0,255)"
        parts.append(f"{ch.lower()}='{expr}'")
    return "lutrgb=" + ":".join(parts) if parts else ""


def _cdf(counts: tuple[int, ...]) -> list[float]:
    """Each value's place in the distribution, 0..1 (mid-point of its own share)."""
    total = max(sum(counts), 1)
    out: list[float] = []
    below = 0
    for c in counts:
        out.append((below + c / 2) / total)
        below += c
    return out


def histogram_map(src: tuple[int, ...], ref: tuple[int, ...]) -> list[float]:
    """For each value 0..255 of *src*, the value at the same place in *ref*'s
    distribution (histogram matching), smoothed a little and never decreasing,
    so a gradient stays a gradient."""
    if not any(ref):  # nothing to match: keep the clip as it is
        return [float(v) for v in range(256)]
    s_cdf = _cdf(src)
    ref_points = [(p, float(v)) for v, (p, n) in enumerate(zip(_cdf(ref), ref, strict=True)) if n]
    out: list[float] = []
    j = 0
    for p in s_cdf:
        while j < len(ref_points) - 1 and ref_points[j + 1][0] < p:
            j += 1
        (p0, v0), (p1, v1) = ref_points[j], ref_points[min(j + 1, len(ref_points) - 1)]
        if p <= p0 or p1 <= p0:
            out.append(v0 if p <= p0 else v1)
        else:
            out.append(v0 + (v1 - v0) * (p - p0) / (p1 - p0))
    radius = [min(3, i, 255 - i) for i in range(256)]  # narrower at the ends, which stay put
    windows = [out[i - r : i + r + 1] for i, r in enumerate(radius)]
    smooth = [sum(w) / len(w) for w in windows]
    for i in range(1, 256):
        smooth[i] = max(smooth[i], smooth[i - 1])
    return smooth


def histogram_lut(
    src: Histograms, ref: Histograms, *, strength: float = 1.0, channels: str = "RGB"
) -> str:
    """The text of a 256-step 1D .cube LUT moving *src*'s channels to *ref*'s
    distribution, at *strength* (0 keeps the clip as it is)."""
    strength = min(max(strength, 0.0), 1.0)
    maps: list[list[float]] = []
    for ch in "RGB":
        ident = [float(v) for v in range(256)]
        target = histogram_map(src[ch], ref[ch]) if ch in channels else ident
        maps.append([v + strength * (m - v) for v, m in zip(ident, target, strict=True)])
    lines = ["LUT_1D_SIZE 256"]
    lines += [f"{r / 255:.6f} {g / 255:.6f} {b / 255:.6f}" for r, g, b in zip(*maps, strict=True)]
    return "\n".join(lines) + "\n"


def build_histogram_filter(
    src: Histograms, ref: Histograms, *, strength: float = 1.0, channels: str = "RGB"
) -> str:
    """A lut1d filter matching the histograms ('' if no channel is chosen).
    The LUT is written once to the cache, named by what it holds."""
    if not any(ch in channels for ch in "RGB"):
        return ""
    from core.paths import cache_dir

    text = histogram_lut(src, ref, strength=strength, channels=channels)
    folder = os.path.join(cache_dir(), "colour_match")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{hashlib.sha256(text.encode()).hexdigest()[:16]}.cube")
    if not os.path.isfile(path):
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="ascii", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, path)
    return f"lut1d=file={fl.filter_path(path)}:interp=linear"
