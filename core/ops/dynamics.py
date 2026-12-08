"""
core/ops/dynamics.py - Audio Dynamics (gui/pages/audio/dynamics.py): rumble and hiss
filters, gate, EQ, compressor, de-esser, stereo width and limiter, in that order.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


def _linear(db: float) -> float:
    return 10 ** (db / 20)


@dataclass(frozen=True, slots=True)
class Gate:
    threshold: float  # dB
    ratio: float
    attack: float  # ms
    release: float  # ms


@dataclass(frozen=True, slots=True)
class Compressor:
    threshold: float  # dB
    ratio: float
    attack: float  # ms
    release: float  # ms
    makeup: float  # dB


@dataclass(frozen=True, slots=True, kw_only=True)
class Dynamics:
    """Each stage is off when None (or, for the EQ, empty)."""

    cleanup: tuple[float, float] | None = None  # (high-pass Hz, low-pass Hz)
    gate: Gate | None = None
    eq: Sequence[tuple[str, int, float]] = ()  # (lowshelf | peaking | highshelf, Hz, dB)
    compressor: Compressor | None = None
    deesser: tuple[float, float] | None = None  # (Hz, intensity 0..1)
    width: float | None = None  # stereo width: 0 mono, 1 as it is, 2.5 much wider
    channels: int = 2  # the width is only changed on stereo sound
    limit: float | None = None  # ceiling, dB
    sample_rate: int = 48000


def _eq(bands: Sequence[tuple[str, int, float]]) -> list[str]:
    """Real shelving filters at the ends, peaking bands in between; flat bands skipped."""
    out: list[str] = []
    for ftype, freq, gain in bands:
        if abs(gain) <= 0.1:
            continue
        if ftype in ("lowshelf", "highshelf"):
            out.append(f"{ftype}=f={freq}:g={gain:.1f}")
        else:
            out.append(f"equalizer=f={freq}:t=q:w=1.0:g={gain:.1f}")
    return out


#: a low-pass at or above this leaves the top end alone
LOWPASS_OFF = 20000


def _cleanup(highpass: float, lowpass: float, sample_rate: int) -> list[str]:
    """Rumble cut below *highpass* Hz and hiss cut above *lowpass* Hz (12 dB per
    octave each); a low-pass of LOWPASS_OFF or past what the sound holds is left out."""
    out = [f"highpass=f={highpass:.0f}:poles=2"] if highpass > 0 else []
    if lowpass < min(LOWPASS_OFF, sample_rate / 2):
        out.append(f"lowpass=f={lowpass:.0f}:poles=2")
    return out


def dynamics_filter(d: Dynamics) -> str:
    parts: list[str] = []
    if d.cleanup is not None:
        parts += _cleanup(*d.cleanup, d.sample_rate)
    if d.gate is not None:
        g = d.gate
        parts.append(
            f"agate=threshold={_linear(g.threshold):.6f}:ratio={g.ratio:.1f}:attack={g.attack:.1f}:release={g.release:.1f}"
        )
    parts += _eq(d.eq)
    if d.compressor is not None:
        c = d.compressor
        parts.append(
            f"acompressor=threshold={_linear(c.threshold):.6f}:ratio={c.ratio:.1f}"
            f":attack={c.attack:.1f}:release={c.release:.1f}:makeup={_linear(c.makeup):.4f}"
        )
    if d.deesser is not None:
        # deesser: i = intensity 0-1, m = max reduction 0-1, f = frequency as a fraction of Nyquist
        freq, intensity = d.deesser
        f = min(max(freq / (d.sample_rate / 2), 0.01), 0.99)
        parts.append(f"deesser=i={min(max(intensity, 0.0), 1.0):.2f}:m=0.5:f={f:.3f}:s=o")
    if d.width is not None and d.channels == 2 and abs(d.width - 1.0) > 0.01:
        parts.append(f"extrastereo=m={min(max(d.width, 0.0), 2.5):.2f}")
    if d.limit is not None:
        parts.append(
            f"alimiter=level_in=1:level_out={_linear(d.limit):.6f}:limit=1:attack=5:release=50"
        )
    return ",".join(parts) if parts else "anull"


@dataclass(frozen=True, slots=True, kw_only=True)
class VoicePreset:
    """A starting point for the Audio Dynamics page: gate, compressor, EQ gains
    (one (Hz, dB) per band) and limiter."""

    gate_thresh: float
    gate_ratio: float
    comp_thresh: float
    comp_ratio: float
    comp_attack: float
    comp_release: float
    eq: tuple[tuple[int, float], ...]
    limit_thresh: float
