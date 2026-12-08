"""
core/ops/deinterlace.py - command builders for gui/pages/visuals/deinterlace.py (also used by core/cli/).

Pure functions: values in, FFmpeg arguments out - no widgets, no window; and
:func:`scan_fields`, which watches a stretch of the video with ``idet`` to
say whether it really is interlaced (files often say otherwise).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from core import ffmpeg as ff

#: frames ``idet`` looks at: enough to be sure, a few seconds' work
SCAN_FRAMES = 400


def deinterlace_chain(mode: str, engine: str = "bwdif", order: str = "auto") -> str:
    parts = [] if order == "auto" else [f"setfield={order}"]
    if mode == "ivtc":
        parts += [
            "fieldmatch=order=" + ("auto" if order == "auto" else order[:3]),
            "yadif=deint=interlaced",
            "decimate",
        ]
        return ",".join(parts)
    rate = "send_field" if mode == "double" else "send_frame"
    deint = "interlaced" if mode == "smart" else "all"
    if mode == "smart":
        parts.append("idet")
    if engine == "w3fdif":
        parts.append(
            f"w3fdif=filter=complex:mode={'field' if mode == 'double' else 'frame'}:deint={deint}"
        )
    elif engine == "estdif":
        parts.append(f"estdif=mode={'field' if mode == 'double' else 'frame'}:deint={deint}")
    else:
        parts.append(f"{engine}=mode={rate}:deint={deint}")
    return ",".join(p for p in parts if p)


@dataclass(frozen=True, slots=True)
class FieldScan:
    """What ``idet`` saw: frames it judged top or bottom field first,
    progressive or couldn't tell, and of the *frames* it looked at, how many
    had a field *repeated* (the mark of telecined film)."""

    tff: int = 0
    bff: int = 0
    progressive: int = 0
    undetermined: int = 0
    repeated: int = 0
    frames: int = 0

    @property
    def looked_at(self) -> int:
        """Frames looked at (as ``idet`` counts them)."""
        return self.tff + self.bff + self.progressive + self.undetermined

    @property
    def verdict(self) -> str:
        """ "telecine", "interlaced", "progressive", "mixed" or "unknown"."""
        judged = self.tff + self.bff + self.progressive
        if judged < 10:
            return "unknown"
        if self.frames and self.repeated / self.frames >= 0.15:
            return "telecine"
        major, minor = max(self.tff, self.bff), min(self.tff, self.bff)
        if major / judged >= 0.5 and major >= 3 * minor:
            return "interlaced"
        if (self.tff + self.bff) / judged < 0.1:
            return "progressive"
        return "mixed"

    @property
    def order(self) -> str:
        """The field order seen ("tff" / "bff"), or "auto" when it isn't clear."""
        if self.verdict != "interlaced":
            return "auto"
        return "tff" if self.tff >= self.bff else "bff"

    def advice(self) -> tuple[str, str] | None:
        """(mode, field order) to use, or None when nothing needs changing."""
        return {
            "telecine": ("ivtc", "auto"),
            "interlaced": ("smart", self.order),
            "mixed": ("smart", "auto"),
        }.get(self.verdict)


_DETECTION = re.compile(
    r"Multi frame detection:\s*TFF:\s*(\d+)\s*BFF:\s*(\d+)\s*"
    r"Progressive:\s*(\d+)\s*Undetermined:\s*(\d+)"
)
_REPEATED = re.compile(r"Repeated Fields:\s*Neither:\s*(\d+)\s*Top:\s*(\d+)\s*Bottom:\s*(\d+)")


def parse_idet(log: str) -> FieldScan:
    """The counts in ``idet``'s report in an FFmpeg log (its last report: an
    empty one may come first, from FFmpeg trying the graph)."""
    found = _DETECTION.findall(log)
    if not found:
        return FieldScan()
    rep = _REPEATED.findall(log)
    tff, bff, prog, und = (int(n) for n in found[-1])
    neither, top, bottom = (int(n) for n in rep[-1]) if rep else (0, 0, 0)
    return FieldScan(tff, bff, prog, und, top + bottom, neither + top + bottom)


def scan_cmd(path: str, start: float, frames: int = SCAN_FRAMES) -> list[str]:
    """Watch *frames* frames of *path* from *start* s with ``idet`` (nothing written)."""
    return [
        ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-ss", ff.ts(start), "-i", path,
        "-an", "-sn", "-dn", "-frames:v", str(frames), "-vf", "idet", "-f", "null", "-",
    ]  # fmt: skip


def scan_fields(path: str, duration: float) -> FieldScan:
    """Look at a stretch of *path* (from a quarter in when it is long, so
    titles and black leaders don't decide) and count its interlaced frames."""
    start = duration * 0.25 if duration > 40 else 0.0
    r = ff.capture(scan_cmd(path, start), timeout=180)
    return parse_idet(f"{r.stdout}\n{r.stderr}")
