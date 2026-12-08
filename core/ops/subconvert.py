"""
core/ops/subconvert.py - the Subtitle Converter (gui/pages/social/subtitle_converter.py):
SRT, WebVTT, ASS and LRC (song lyrics) into each other, from a file or a
text subtitle track inside a video, optionally moved earlier / later or
re-timed for another frame rate.

FFmpeg converts between SRT, VTT and ASS.  LRC is read and written here:
FFmpeg's LRC reader leaves the last line with no length and its writer keeps
formatting tags, which lyrics files don't use.  Timing changes are made here
too, on the converted text - FFmpeg's own offsets shift subtitle files by
where their first line is, not by the amount asked for.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import dataclass

from core import ffmpeg as ff
from core.ops.subtitles import to_utf8_copy

# format -> (extension, FFmpeg subtitle encoder; None: made here from SRT)
FORMATS: dict[str, tuple[str, str | None]] = {
    "srt": (".srt", "srt"),
    "vtt": (".vtt", "webvtt"),
    "ass": (".ass", "ass"),
    "lrc": (".lrc", None),
}
SUBTITLE_FILE_EXTS = (".srt", ".vtt", ".ass", ".ssa", ".lrc", ".sub", ".sbv", ".txt")
PICTURE_CODECS = ("hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle", "xsub", "dvb_teletext")
LAST_LINE = 4.0  # seconds a lyrics line without a following one stays up
FRAME_RATE_FIXES: dict[str, float] = {
    "none": 1.0,
    "23.976_to_25": 24000 / 1001 / 25,
    "25_to_23.976": 25 / (24000 / 1001),
    "24_to_25": 24 / 25,
    "25_to_24": 25 / 24,
    "23.976_to_24": (24000 / 1001) / 24,
    "24_to_23.976": 24 / (24000 / 1001),
}


@dataclass(frozen=True, slots=True)
class Retime:
    """New time = old time × *factor* + *shift* (seconds; negative is earlier)."""

    shift: float = 0.0
    factor: float = 1.0

    def __call__(self, seconds: float) -> float:
        return seconds * self.factor + self.shift

    @property
    def changes(self) -> bool:
        return abs(self.shift) > 1e-6 or abs(self.factor - 1.0) > 1e-9


def is_picture(codec: str) -> bool:
    """Picture subtitles (Blu-ray, DVD) can't become text without OCR."""
    return codec in PICTURE_CODECS


# ── LRC ─────────────────────────────────────────────────────────────────────

_LRC_STAMP = re.compile(r"\[(\d+):(\d{1,2}(?:[.:]\d{1,3})?)\]")
_LRC_OFFSET = re.compile(r"\[offset:\s*([+-]?\d+)\s*\]", re.I)
_TAGS = re.compile(r"\{[^}]*\}|<[^>]*>")


def _srt_time(seconds: float) -> str:
    ms = max(0, round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _lrc_seconds(minutes: str, rest: str) -> float:
    return int(minutes) * 60 + float(rest.replace(":", "."))


def lrc_to_srt(text: str) -> str:
    """Lyrics (``[mm:ss.xx]line``, several stamps per line allowed) as SRT: each
    line stays up until the next one; an empty line ends the one before."""
    m = _LRC_OFFSET.search(text)
    offset = int(m.group(1)) / 1000 if m else 0.0  # + shows the words sooner
    lines: list[tuple[float, str]] = []
    for raw in text.splitlines():
        stamps = _LRC_STAMP.findall(raw)
        if not stamps:
            continue
        words = _TAGS.sub("", _LRC_STAMP.sub("", raw)).strip()
        lines += [(_lrc_seconds(a, b) - offset, words) for a, b in stamps]
    lines.sort(key=lambda x: x[0])
    out: list[str] = []
    for i, (start, words) in enumerate(lines):
        if not words:
            continue
        end = lines[i + 1][0] if i + 1 < len(lines) else start + LAST_LINE
        if end > start:
            out.append(f"{len(out) + 1}\n{_srt_time(start)} --> {_srt_time(end)}\n{words}\n")
    return "\n".join(out)


def srt_to_lrc(text: str) -> str:
    """SRT as lyrics: one line per subtitle (formatting dropped), and an empty
    stamped line where a gap starts, so the words don't stay up too long."""
    out: list[str] = []
    last_end: float | None = None
    for start, end, body in _srt_blocks(text):
        if last_end is not None and start - last_end > 0.5:
            out.append(f"{_lrc_stamp(last_end)}")
        words = " ".join(_TAGS.sub("", ln).strip() for ln in body if ln.strip())
        out.append(f"{_lrc_stamp(start)}{words}")
        last_end = end
    if last_end is not None:
        out.append(_lrc_stamp(last_end))
    return "\n".join(out) + "\n"


def _lrc_stamp(seconds: float) -> str:
    cs = max(0, round(seconds * 100))
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"[{m:02d}:{s:02d}.{cs:02d}]"


# ── Re-timing the converted text ────────────────────────────────────────────

_SRT_TIME = re.compile(r"(\d+):(\d{2}):(\d{2})[,.](\d{3})")
_VTT_TIME = re.compile(r"(?:(\d+):)?(\d{2}):(\d{2})\.(\d{3})")
_ASS_LINE = re.compile(r"^(Dialogue:\s*[^,]*,)(\d+:\d{2}:\d{2}\.\d{2}),(\d+:\d{2}:\d{2}\.\d{2}),")


def _hms(h: str | None, m: str, s: str, frac: str) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(frac) / 10 ** len(frac)


def _srt_blocks(text: str) -> list[tuple[float, float, list[str]]]:
    """(start, end, text lines) of each SRT subtitle."""
    out: list[tuple[float, float, list[str]]] = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        lines = block.split("\n")
        timing = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if timing is None:
            continue
        times = _SRT_TIME.findall(lines[timing])
        if len(times) < 2:
            continue
        out.append((_hms(*times[0]), _hms(*times[1]), lines[timing + 1 :]))
    return out


def _vtt_time(seconds: float) -> str:
    return _srt_time(seconds).replace(",", ".")


def _ass_time(seconds: float) -> str:
    cs = max(0, round(seconds * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _retime_blocks(text: str, fmt: str, r: Retime) -> str:
    """SRT / VTT: every cue re-timed; cues now ending before 0 dropped, SRT renumbered."""
    pattern, write = (_SRT_TIME, _srt_time) if fmt == "srt" else (_VTT_TIME, _vtt_time)
    kept: list[list[str]] = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        lines = block.split("\n")
        timing = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if timing is None:  # the WEBVTT header, notes, styles (SRT has none)
            if fmt != "srt":
                kept.append(lines)
            continue
        times = pattern.findall(lines[timing])
        if len(times) < 2:
            continue
        start, end = r(_hms(*times[0])), r(_hms(*times[1]))
        if end <= 0:
            continue
        rest = lines[timing].split("-->", 1)[1].strip().split(None, 1)
        settings = f" {rest[1]}" if len(rest) > 1 else ""  # VTT cue settings
        lines[timing] = f"{write(max(start, 0.0))} --> {write(end)}{settings}"
        kept.append(lines[timing:] if fmt == "srt" else lines)
    if fmt == "srt":
        return "\n\n".join(f"{n}\n" + "\n".join(b) for n, b in enumerate(kept, 1)) + "\n"
    return "\n\n".join("\n".join(b) for b in kept) + "\n"


def _retime_ass(text: str, r: Retime) -> str:
    out: list[str] = []
    for line in text.splitlines():
        m = _ASS_LINE.match(line)
        if m:
            start = r(_hms(*re.split(r"[:.]", m.group(2))))
            end = r(_hms(*re.split(r"[:.]", m.group(3))))
            if end <= 0:
                continue
            line = f"{m.group(1)}{_ass_time(max(start, 0.0))},{_ass_time(end)}," + line[m.end() :]
        out.append(line)
    return "\n".join(out) + "\n"


def _retime_lrc(text: str, r: Retime) -> str:
    out: list[str] = []
    for line in text.splitlines():
        stamps = _LRC_STAMP.findall(line)
        if not stamps:
            out.append(line)
            continue
        times = [r(_lrc_seconds(a, b)) for a, b in stamps]
        if all(x < 0 for x in times):
            continue
        out.append("".join(_lrc_stamp(x) for x in times if x >= 0) + _LRC_STAMP.sub("", line))
    return "\n".join(out) + "\n"


def retime(text: str, fmt: str, r: Retime) -> str:
    """*text* (in *fmt*) with every time changed by *r*."""
    if not r.changes:
        return text
    if fmt == "ass":
        return _retime_ass(text, r)
    if fmt == "lrc":
        return _retime_lrc(text, r)
    return _retime_blocks(text, fmt, r)


# ── Hearing-impaired text out ───────────────────────────────────────────────

_SOUNDS = re.compile(r"\[[^\]\n]*\]|\([^)\n]*\)")  # [door slams], (laughs)
_SPEAKER = re.compile(r"^((?:\{[^}]*\})*\s*-?\s*)[A-Z][A-Z0-9 .'&\-]*[A-Z0-9]:(?=\s|$)\s*")
_NO_WORDS = re.compile(r"^[\s\-♪♫#*.,:;!?…]*$")  # nothing left but music notes and punctuation


def clean_line(line: str) -> str:
    """One subtitle line without descriptions of sounds ([door slams], (laughs)),
    a speaker's name in capitals (JOHN:) or music notes alone ("" when nothing
    is left).  ASS override tags ({\\i1}) at its start are kept."""
    text = _SPEAKER.sub(r"\1", _SOUNDS.sub("", line))
    text = re.sub(r"^((?:\{[^}]*\})*)\s+", r"\1", re.sub(r"  +", " ", text)).rstrip()
    bare = _TAGS.sub("", text)
    return "" if _NO_WORDS.match(bare) else text


def _clean_blocks(text: str, fmt: str) -> str:
    """SRT / VTT with every cue's text cleaned; cues left empty dropped, SRT renumbered."""
    kept: list[list[str]] = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        lines = block.split("\n")
        timing = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if timing is None:  # the WEBVTT header, notes, styles
            if fmt != "srt":
                kept.append(lines)
            continue
        words = [c for c in (clean_line(ln) for ln in lines[timing + 1 :]) if c]
        if words:
            kept.append(
                (lines[timing : timing + 1] if fmt == "srt" else lines[: timing + 1]) + words
            )
    if fmt == "srt":
        return "\n\n".join(f"{n}\n" + "\n".join(b) for n, b in enumerate(kept, 1)) + "\n"
    return "\n\n".join("\n".join(b) for b in kept) + "\n"


def _clean_ass(text: str) -> str:
    out: list[str] = []
    for line in text.splitlines():
        if line.startswith("Dialogue:"):
            fields = line.split(",", 9)
            if len(fields) == 10:
                parts = [c for c in (clean_line(p) for p in fields[9].split("\\N")) if c]
                if not parts:
                    continue
                line = ",".join(fields[:9]) + "," + "\\N".join(parts)
        out.append(line)
    return "\n".join(out) + "\n"


def clean_hearing_impaired(text: str, fmt: str) -> str:
    """*text* (SRT, VTT or ASS) without the hearing-impaired extras (see clean_line)."""
    return _clean_ass(text) if fmt == "ass" else _clean_blocks(text, fmt)


# ── The conversion ──────────────────────────────────────────────────────────


def convert_cmd(src: str, track: int | None, encoder: str, out: str) -> list[str]:
    """*src* (a subtitle file, or a video's subtitle stream *track*) as *encoder*."""
    cmd = [ff.ffmpeg_path(), "-y", "-hide_banner", "-nostdin", "-i", src]
    cmd += ["-map", f"0:{track}" if track is not None else "0:s:0"]
    cmd += ["-c:s", encoder, "-map_metadata", "-1", "-fflags", "+bitexact"]
    return [*cmd, out]


@dataclass(frozen=True, slots=True, kw_only=True)
class Conversion:
    src: str
    fmt: str  # a FORMATS key
    track: int | None = None  # a video's subtitle stream index; None: *src* is a subtitle file
    retime: Retime = Retime()
    clean: bool = False  # leave out the hearing-impaired extras (clean_line)

    def run(
        self,
        work: str,
        run: Callable[[list[str]], object],
        out: str,
        log: Callable[[str], None] | None = None,
    ) -> None:
        """Convert into *out*, using the empty folder *work*; *run(cmd)* runs FFmpeg."""
        src = self.src
        if self.track is None:  # a file: as UTF-8 first, whatever it was written in
            src = to_utf8_copy(src, work)
            if src.lower().endswith(".lrc"):
                with open(src, encoding="utf-8") as fh:
                    text = lrc_to_srt(fh.read())
                src = os.path.join(work, "lyrics.srt")
                with open(src, "w", encoding="utf-8") as fh:
                    fh.write(text)
        encoder = FORMATS[self.fmt][1]
        middle = os.path.join(work, "converted" + (FORMATS[self.fmt][0] if encoder else ".srt"))
        run(convert_cmd(src, self.track, encoder or "srt", middle))
        with open(middle, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        if self.clean:
            text = clean_hearing_impaired(text, self.fmt if encoder else "srt")
        if encoder is None:  # lyrics: re-timed as subtitles first, so a line
            text = srt_to_lrc(retime(text, "srt", self.retime))  # running over 0 stays
        else:
            text = retime(text, self.fmt, self.retime)
        if log is not None and self.retime.changes:
            log(f"Times changed: ×{self.retime.factor:.5f}, {self.retime.shift:+.3f} s")
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
