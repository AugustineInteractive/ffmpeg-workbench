"""
core/vision/sounds.py - what can be heard when: Google's YAMNet names 521
kinds of sound (speech, laughter, applause, cheering, music, explosions...)
every 0.48 seconds.

Auto Highlights (core/ops/highlights.py) uses it to find the lively moments:
people laughing, a crowd cheering, someone shouting.
"""

from __future__ import annotations

import csv
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from core import ffmpeg as ff
from core import packs
from core import proc as _proc
from core.vision import session

RATE: Final = 16000
HOP: Final = 0.48  # seconds between YAMNet's readings
CHUNK_SECONDS: Final = 60.0  # read this much sound at a time

#: the kinds of sound that make a moment lively, by what they say about it
LIVELY: Final = {
    "laughter": (
        "Laughter",
        "Belly laugh",
        "Giggle",
        "Chuckle, chortle",
        "Snicker",
        "Baby laughter",
    ),
    "cheering": ("Cheering", "Applause", "Crowd", "Clapping", "Whoop", "Children shouting"),
    "shouting": ("Shout", "Yell", "Screaming", "Battle cry", "Gasp"),
    "impact": (
        "Explosion",
        "Boom",
        "Gunshot, gunfire",
        "Crash",
        "Smash, crash",
        "Bang",
        "Fireworks",
    ),
    "music": ("Music",),
    "speech": ("Speech", "Conversation", "Narration, monologue"),
}


@dataclass(frozen=True)
class Moment:
    t: float
    scores: dict[str, float]  # LIVELY kind -> 0..1


def class_names() -> list[str]:
    with open(packs.model("yamnet_class_map.csv"), encoding="utf-8", newline="") as f:
        return [row["display_name"] for row in csv.DictReader(f)]


def _columns() -> dict[str, list[int]]:
    names = class_names()
    index = {n: i for i, n in enumerate(names)}
    return {kind: [index[n] for n in wanted if n in index] for kind, wanted in LIVELY.items()}


def read_sound(src: str, start: float, seconds: float) -> npt.NDArray[np.float32]:
    """*seconds* of *src*'s sound from *start*: 16 kHz mono, -1..1."""
    cmd = [
        ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-v", "error", "-ss", f"{start:.3f}",
        "-t", f"{seconds:.3f}", "-i", src, "-map", "0:a:0", "-ac", "1", "-ar", str(RATE),
        "-f", "f32le", "-",
    ]  # fmt: skip
    r = _proc.run(cmd, timeout=600, text=False)
    raw: bytes = r.stdout if r.returncode == 0 else b""
    usable = len(raw) - len(raw) % 4
    out: npt.NDArray[np.float32] = np.ndarray((usable // 4,), dtype=np.float32, buffer=raw[:usable])
    return out.copy()


def listen(
    src: str,
    duration: float,
    *,
    progress: Callable[[float], object] = lambda _f: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> list[Moment]:
    """A :class:`Moment` every 0.48 s through *src*'s sound."""
    net = session("yamnet.onnx")
    name = net.get_inputs()[0].name
    columns = _columns()
    out: list[Moment] = []
    start = 0.0
    while start < duration and not cancelled():
        wave = read_sound(src, start, CHUNK_SECONDS)
        if wave.size < RATE:  # under a second left
            break
        scores = np.asarray(net.run(None, {name: wave})[0], dtype=np.float32)
        for i, row in enumerate(scores):
            kinds = {k: float(row[c].max()) if c else 0.0 for k, c in columns.items()}
            out.append(Moment(start + i * HOP, kinds))
        start += CHUNK_SECONDS
        progress(min(1.0, start / max(duration, 1e-3)))
    return out
