"""
core/ops/highlights.py - Auto Highlights: the liveliest moments of a long
video, ranked, as clips ready for the Shortifier or the Timeline Editor.

Every half second gets a score from what can be measured:

* what is heard (core/vision/sounds.py, Google's YAMNet): laughter, cheering
  and applause, shouting, bangs and crashes, lively talk;
* how loud it is, against the video's usual level (peaks stand out);
* how fast the picture cuts (scene changes);
* whether someone's face is on screen (core/vision/faces.py, sampled);

then the best windows of the chosen length are picked, never overlapping,
and their ends moved to a nearby quiet moment, scene cut or - when a
transcript is given - the end of a sentence, so clips don't start or stop
mid-word.  Each comes with the reasons it was picked.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

from core import ffmpeg as ff
from core import proc as _proc
from core.queue_manager import TaskContext
from core.vision import faces, frames, sounds

STEP = 0.5  # seconds per score
Floats = npt.NDArray[np.float32]

#: how much each kind of signal counts
WEIGHTS = {
    "laughter": 1.3,
    "cheering": 1.2,
    "shouting": 0.9,
    "impact": 0.8,
    "loud": 0.6,
    "cuts": 0.45,
    "faces": 0.2,
    "speech": 0.25,
}


@dataclass(frozen=True)
class Highlight:
    start: float
    end: float
    score: float
    reasons: tuple[str, ...]  # WEIGHTS keys, strongest first

    @property
    def length(self) -> float:
        return self.end - self.start


@dataclass
class Signals:
    """Every signal, one value per STEP seconds (0..1)."""

    duration: float
    values: dict[str, Floats] = field(default_factory=dict[str, Floats])
    quiet: list[float] = field(default_factory=list[float])  # moments of near-silence
    cuts: list[float] = field(default_factory=list[float])  # scene changes
    sentences: list[tuple[float, float]] = field(default_factory=list[tuple[float, float]])

    @property
    def size(self) -> int:
        return max(1, math.ceil(self.duration / STEP))


def _grid(duration: float, times: Sequence[float], values: Sequence[float]) -> Floats:
    """Readings at *times* onto the STEP grid (the highest in each slot)."""
    n = max(1, math.ceil(duration / STEP))
    out = np.zeros(n, dtype=np.float32)
    for t, v in zip(times, values, strict=True):
        i = min(n - 1, max(0, int(t / STEP)))
        out[i] = max(float(out[i]), float(v))
    return out


def hear(
    sig: Signals, src: str, progress: Callable[[float], object], cancelled: Callable[[], bool]
) -> None:
    """The sound: YAMNet's kinds of sound, and loudness (with its quiet moments)."""
    moments = sounds.listen(src, sig.duration, progress=progress, cancelled=cancelled)
    times = [m.t for m in moments]
    for kind in ("laughter", "cheering", "shouting", "impact", "speech"):
        sig.values[kind] = _grid(sig.duration, times, [m.scores.get(kind, 0.0) for m in moments])
    loud = _loudness(src, sig.duration, cancelled)
    if loud.size:
        median = float(np.median(loud))
        spread = (_pct(loud, 90) - median) or 1.0
        sig.values["loud"] = np.minimum(
            np.maximum((loud - median) / spread, np.float32(0)), np.float32(1)
        ).astype(np.float32)
        quiet_level = _pct(loud, 10) + 3.0
        sig.quiet = [i * STEP for i, v in enumerate(loud) if v <= quiet_level]


def _loudness(src: str, duration: float, cancelled: Callable[[], bool]) -> Floats:
    """Loudness (dB) per STEP."""
    levels: list[float] = []
    start = 0.0
    per = int(sounds.RATE * STEP)
    while start < duration and not cancelled():
        wave = sounds.read_sound(src, start, sounds.CHUNK_SECONDS)
        if wave.size == 0:
            break
        for i in range(0, wave.size - per + 1, per):
            rms = float(np.sqrt(np.mean(np.square(wave[i : i + per])))) + 1e-6
            levels.append(20 * math.log10(rms))
        start += sounds.CHUNK_SECONDS
    return np.asarray(levels[: max(1, math.ceil(duration / STEP))], dtype=np.float32)


_PTS = re.compile(r"pts_time:([0-9.]+)")


def see(
    sig: Signals,
    src: str,
    cancelled: Callable[[], bool],
    *,
    scene: float = 0.3,
    face_every: float = 2.0,
) -> None:
    """The picture: scene cuts, and faces (one look every *face_every* seconds)."""
    cmd = [
        ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-i", src, "-map", "0:v:0", "-an",
        "-vf", f"scale=320:-2,select='gt(scene,{scene})',showinfo", "-f", "null", "-",
    ]  # fmt: skip
    r = _proc.run(cmd, timeout=3600)
    sig.cuts = [float(m.group(1)) for m in _PTS.finditer(r.stderr or "")]
    ones = [1.0] * len(sig.cuts)
    cut_grid = _grid(sig.duration, sig.cuts, ones)
    k = max(1, round(8 / STEP))  # cuts per ~8 seconds
    density = np.convolve(cut_grid, np.ones(k, dtype=np.float32), mode="same") / 4
    sig.values["cuts"] = np.minimum(density, np.float32(1)).astype(np.float32)
    clip = frames.open_clip(src, max_side=480)
    finder = faces.FaceFinder(mesh=False, min_score=0.75)
    stride = max(1, round(face_every * clip.fps))
    times: list[float] = []
    present: list[float] = []
    for n, image in enumerate(frames.frames(clip, cancelled=cancelled)):
        if n % stride:
            continue
        found = finder.find(image)
        biggest = max((f.box[2] * f.box[3] for f in found), default=0.0)
        times.append(n / clip.fps)
        present.append(min(1.0, biggest / (clip.width * clip.height) * 12) if found else 0.0)
    grid = _grid(sig.duration, times, present)
    k = max(1, round(face_every / STEP))  # hold each look until the next
    sig.values["faces"] = _hold(grid, k)


def _pct(values: Floats, q: float) -> float:
    """The *q*-th percentile (nearest rank)."""
    ordered = sorted(float(v) for v in values)
    return ordered[min(len(ordered) - 1, max(0, round(q / 100 * (len(ordered) - 1))))]


def _hold(values: Floats, k: int) -> Floats:
    out = values.copy()
    last = 0.0
    left = 0
    for i, v in enumerate(values):
        if v > 0 or left <= 0:
            last, left = float(v), k
        out[i] = last
        left -= 1
    return out


def score(sig: Signals) -> Floats:
    """The liveliness of every STEP, from all the signals."""
    total = np.zeros(sig.size, dtype=np.float32)
    for name, weight in WEIGHTS.items():
        v = sig.values.get(name)
        if v is not None:
            total[: v.size] += v[: sig.size] * np.float32(weight)
    return total


def pick(sig: Signals, *, length: float, count: int, min_gap: float = 2.0) -> list[Highlight]:
    """The best *count* windows of about *length* seconds, not overlapping."""
    s = score(sig)
    n = max(1, round(length / STEP))
    if s.size <= n:
        return [_highlight(sig, 0, s.size, s)] if s.size else []
    # a window's worth: its average, plus its best moment (a big laugh counts)
    window = np.convolve(s, np.ones(n, dtype=np.float32), mode="valid") / n
    peaks = np.asarray([float(s[i : i + n].max()) for i in range(window.size)], dtype=np.float32)
    worth = window + peaks * np.float32(0.35)
    taken: list[tuple[int, int]] = []
    out: list[Highlight] = []
    for i in sorted(range(worth.size), key=lambda j: -float(worth[j])):
        a, b = int(i), int(i) + n
        gap = round(min_gap / STEP)
        if any(a < tb + gap and b > ta - gap for ta, tb in taken):
            continue
        taken.append((a, b))
        out.append(_highlight(sig, a, b, s))
        if len(out) >= count:
            break
    return out


def _highlight(sig: Signals, a: int, b: int, s: Floats) -> Highlight:
    start, end = snap(sig, a * STEP, min(sig.duration, b * STEP))
    part = slice(a, b)
    weights = {
        name: float(v[part].max()) * WEIGHTS[name]
        for name, v in sig.values.items()
        if name in WEIGHTS and v[part].size
    }
    reasons = tuple(k for k, w in sorted(weights.items(), key=lambda kv: -kv[1]) if w >= 0.15)[:3]
    return Highlight(start, end, float(s[part].mean()) if s[part].size else 0.0, reasons)


def snap(sig: Signals, start: float, end: float, reach: float = 3.0) -> tuple[float, float]:
    """Move a clip's ends (up to *reach* seconds) to where cutting looks
    natural: a sentence's start or end, else a scene cut, else a quiet moment."""

    def near(t: float, options: Sequence[float]) -> float | None:
        close = [o for o in options if abs(o - t) <= reach]
        return min(close, key=lambda o: abs(o - t)) if close else None

    starts = [a for a, _b in sig.sentences]
    ends = [b for _a, b in sig.sentences]
    new_start = near(start, starts) if starts else None
    new_start = new_start if new_start is not None else near(start, sig.cuts)
    new_start = new_start if new_start is not None else near(start, sig.quiet)
    new_end = near(end, ends) if ends else None
    new_end = new_end if new_end is not None else near(end, sig.cuts)
    new_end = new_end if new_end is not None else near(end, sig.quiet)
    s = max(0.0, new_start if new_start is not None else start)
    e = min(sig.duration, new_end if new_end is not None else end)
    if e - s < (end - start) * 0.5:  # snapping must not wreck the clip
        return start, end
    return round(s, 2), round(e, 2)


def find(
    src: str,
    *,
    length: float = 30.0,
    count: int = 8,
    sentences: Sequence[tuple[float, float]] = (),
    progress: Callable[[float], object] = lambda _f: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> list[Highlight]:
    """The highlights of *src*, best first."""
    info = ff.probe(src)
    sig = Signals(info.duration or 0.0, sentences=list(sentences))
    if info.has_audio:
        hear(sig, src, lambda f: progress(0.6 * f), cancelled)
    if info.has_video and not cancelled():
        see(sig, src, cancelled)
    progress(1.0)
    if cancelled():
        return []
    return pick(sig, length=length, count=count)


# ── sentences (optional) ──────────────────────────────────────────────────────

SPEECH_MODELS = ("small", "base", "turbo", "tiny")  # the first one installed is used


def speech_model() -> str:
    """An installed speech-to-text model ("" when there is none: no download here)."""
    from core import whisper

    return next((k for k in SPEECH_MODELS if whisper.is_installed(k)), "")


def sentences(src: str, ctx: TaskContext, model: str) -> list[tuple[float, float]]:
    """(start, end) of each spoken sentence in *src*, from whisper."""
    import os

    from core import whisper
    from core.ops.karaoke import segments_from_whispercpp

    tmp = ctx.tempdir()
    wav = os.path.join(tmp, "audio.wav")
    ctx.run(whisper.audio_extract_cmd(src, wav))
    base = os.path.join(tmp, "speech")
    ctx.run(
        whisper.transcribe_cmd(wav, whisper.model_path(model), base, formats=("json",), max_len=0)
    )
    return [(line.start, line.end) for line in segments_from_whispercpp(base + ".json")]
