"""
core/ops/scopes.py - Video Scopes (gui/pages/visuals/scopes/): waveform, RGB parade,
histogram, vectorscope and false colour, beside or below the picture (or all four
in a grid), as a video or one snapshot; and a check of the whole video for
blown highlights, very dark stretches and levels outside broadcast range.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import NamedTuple

from core import ffmpeg as ff
from core.filters import even


class Scope(NamedTuple):
    """One row of SCOPES: how it's named, filter chain, display aspect (None: the video's), what it shows."""

    label: str
    chain: str
    aspect: float | None
    help: str


# key: (label, filter chain, display aspect (w/h) or None = same as video, help)
SCOPES: dict[str, Scope] = {
    "waveform": Scope(
        "Waveform (luma)",
        "waveform=m=column:c=1:d=overlay:s=ire:g=green:fl=numbers+dots:i=0.08",
        16 / 9,
        "Brightness across the frame. IRE scale: 0 = black, 100 = white; "
        "anything flat at the top or bottom is clipped.",
    ),
    "parade": Scope(
        "RGB parade",
        "format=gbrp,waveform=m=column:c=7:d=parade:s=ire:g=green:fl=numbers+dots:i=0.08",
        16 / 9,
        "Red, green and blue waveforms side by side - level the three for a neutral white balance.",
    ),
    "histogram": Scope(
        "Histogram (RGB)",
        "format=gbrp,histogram=display_mode=stack:levels_mode=linear",
        4 / 3,
        "How many pixels sit at each level. Piled against an edge = clipping.",
    ),
    "vectorscope": Scope(
        "Vectorscope",
        "vectorscope=m=color2:g=color:f=name:c=auto",
        1.0,
        "Hue (angle) and saturation (distance from centre); the targets mark "
        "the 75% colour bars. Skin tones sit near the line to the top left.",
    ),
    "falsecolor": Scope(
        "False colour (exposure)",
        "pseudocolor=p=turbo",
        None,
        "Exposure map: blue = shadows, green = mid-tones, red = highlights.",
    ),
}
GRID = ("waveform", "parade", "vectorscope", "histogram")


#: what each scope is drawn from on screen: 10 bits a channel, so the scope has
#: four times the levels (1024 rows, not 256) and its lines stay fine when shown big
_VIEW_INPUT = {
    "waveform": "format=yuv444p10le",
    "parade": "format=gbrp10le",
    "histogram": "format=gbrp10le",
    "vectorscope": "format=yuv444p10le",
}


def view_chain(key: str, width: int = 1280, height: int = 720) -> str:
    """Scope *key* drawn for the screen, to fill a *width* x *height* view: from
    10-bit levels (each lit four times as brightly, as there are four times as
    many), at its display aspect, downscaled by area so its lines stay crisp."""
    scope = SCOPES[key]
    chain = scope.chain.removeprefix("format=gbrp,")
    if key in _VIEW_INPUT:
        chain = f"{_VIEW_INPUT[key]},{chain.replace(':i=0.08', ':i=0.32')}"
    if scope.aspect is None:
        return chain
    bw, bh = even(min(width, height * scope.aspect)), even(min(height, width / scope.aspect))
    return f"{chain},scale={bw}:{bh}:flags=area,setsar=1"


def scope_box(key: str, width: int, height: int, *, fit: str = "height") -> tuple[int, int]:
    """Size for scope *key* next to a WxH picture (fit='height') or under it ('width')."""
    aspect = SCOPES[key].aspect or (width / height)
    if fit == "width":
        return even(width), even(width / aspect)
    return even(height * aspect), even(height)


def export_graph(key: str, layout: str, width: int, height: int) -> str:
    """filter_complex graph (output [v]) for a scope video."""

    def chain(k: str, bw: int, bh: int) -> str:
        return f"{SCOPES[k].chain},scale={bw}:{bh},setsar=1,format=yuv420p"

    if layout == "grid":
        hw, hh = even(width / 2), even(height / 2)
        parts = ["[0:v]setsar=1,format=yuv420p,split=5[src][s0][s1][s2][s3]"]
        for i, k in enumerate(GRID):
            parts.append(f"[s{i}]{chain(k, hw, hh)}[g{i}]")
        parts.append("[g0][g1][g2][g3]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0[grid]")
        parts.append(f"[src]scale={2 * hw}:{2 * hh}[pic]")
        parts.append("[pic][grid]hstack=inputs=2[v]")
        return ";".join(parts)
    if layout == "only":
        bw, bh = scope_box(key, width, height)
        return f"[0:v]{chain(key, bw, bh)}[v]"
    fit = "width" if layout == "below" else "height"
    bw, bh = scope_box(key, width, height, fit=fit)
    stack = "vstack" if layout == "below" else "hstack"
    return (
        f"[0:v]setsar=1,format=yuv420p,split[src][s];[s]{chain(key, bw, bh)}[sc];"
        f"[src][sc]{stack}=inputs=2[v]"
    )


# ── Checking the whole video ─────────────────────────────────────────────────

#: pictures a second the whole-video check measures
CHECK_RATE = 2
_CHECK_KEYS = ("YAVG", "YHIGH", "BRNG")
#: 8-bit limited-range levels: a tenth of the picture at white or above is
#: blown out; an average under about 9 % is very dark; more than 5 % of the
#: pixels outside 16-235 (or the colour limits) is outside broadcast range
BLOWN_AT, DARK_BELOW, ILLEGAL_OVER = 234.0, 35.0, 0.05


class Issue(StrEnum):
    """What the whole-video check can find."""

    BLOWN = "blown"  # highlights clipped to white
    DARK = "dark"  # very dark (under-exposed) picture
    ILLEGAL = "illegal"  # levels outside broadcast range


@dataclass(frozen=True, slots=True)
class Finding:
    """One stretch of the video, *start*..*end* seconds, with *issue*."""

    start: float
    end: float
    issue: Issue


def check_cmd(src: str) -> list[str]:
    """Measure *src*'s levels a few times a second (printed to the log)."""
    prints = ",".join(f"metadata=mode=print:key=lavfi.signalstats.{k}" for k in _CHECK_KEYS)
    # bilinear: no sharpening ringing that would push levels out of range by itself
    small = "scale=w='min(480,iw)':h=-2:flags=bilinear"
    graph = f"fps={CHECK_RATE},{small},format=yuv420p,signalstats=stat=brng,{prints}"
    return [
        *[ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-i", src],
        *["-map", "0:v:0", "-an", "-sn", "-vf", graph, "-f", "null", "-"],
    ]


_TIME = re.compile(r"pts_time:\s*(-?[\d.]+)")
_VALUE = re.compile(r"lavfi\.signalstats\.(\w+)=(-?[\d.]+)")


class LevelsCheck:
    """Reads :func:`check_cmd`'s log line by line and says where the problems are."""

    def __init__(self) -> None:
        self._now = 0.0
        self.samples: dict[float, dict[str, float]] = {}

    def feed(self, line: str) -> None:
        if m := _TIME.search(line):
            self._now = float(m.group(1))
        elif m := _VALUE.search(line):
            self.samples.setdefault(self._now, {})[m.group(1)] = float(m.group(2))

    def issues_at(self, at: float) -> list[Issue]:
        s = self.samples.get(at, {})
        found: list[Issue] = []
        if s.get("YHIGH", 0.0) >= BLOWN_AT:
            found.append(Issue.BLOWN)
        if s.get("YAVG", 255.0) < DARK_BELOW:
            found.append(Issue.DARK)
        if s.get("BRNG", 0.0) > ILLEGAL_OVER:
            found.append(Issue.ILLEGAL)
        return found

    def findings(self) -> list[Finding]:
        """Each issue's stretches, in time order (a gap of one sample joins them)."""
        step = 1.0 / CHECK_RATE
        open_at: dict[Issue, tuple[float, float]] = {}  # issue -> (start, last seen)
        found: list[Finding] = []
        for at in sorted(self.samples):
            now = set(self.issues_at(at))
            for issue, (start, last) in list(open_at.items()):
                if issue not in now and at - last > 1.5 * step:
                    found.append(Finding(start, last + step, issue))
                    del open_at[issue]
            for issue in now:
                start, _last = open_at.get(issue, (at, at))
                open_at[issue] = (start, at)
        found += [Finding(s, last + step, i) for i, (s, last) in open_at.items()]
        return sorted(found, key=lambda f: (f.start, f.issue))


def snapshot_cmd(src: str, at: float, graph: str, out: str) -> list[str]:
    """One picture of the scopes (*graph*, output [v]) at *at* seconds."""
    head = [ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-loglevel", "error", "-y"]
    return [
        *head,
        "-ss",
        ff.ts(at),
        "-i",
        src,
        "-filter_complex",
        graph,
        "-map",
        "[v]",
        "-frames:v",
        "1",
        "-update",
        "1",
        out,
    ]
