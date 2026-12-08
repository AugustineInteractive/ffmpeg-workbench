"""
core/subdoc.py - a subtitle file as a document to edit (the Subtitle Editor,
gui/pages/social/subtitle_editor/): SRT, WebVTT and ASS/SSA read into lines
(:class:`Cue`: start, end, text) and written back in the same format.

What the editor doesn't change is written back as it was read: an ASS file's
script info, styles, fonts and comments, a WebVTT file's header, notes and
styles, and - byte for byte - every ASS or WebVTT line whose times and text
weren't touched (its layer, style, margins, cue settings...).  SRT has nothing
but numbers, times and text, so it is written out afresh (renumbered).

Reading and writing the bytes (the encoding the file was in, its BOM, its
line endings) is :func:`read` / :func:`save`; :func:`parse` / :func:`render`
work on text.  :func:`convert` turns a document into another format (Save As).
"""

from __future__ import annotations

import contextlib
import os
import re
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final

from core.errors import InputError
from core.i18n import t
from core.ops.subtitles import Decoded, decode_subtitle_bytes
from core.timecode import Timecode


class SubFormat(StrEnum):
    SRT = "srt"
    VTT = "vtt"
    ASS = "ass"  # also SSA (v4): read and written the same way


#: file extension -> format
EXTENSIONS: Final = {".srt": SubFormat.SRT, ".vtt": SubFormat.VTT, ".ass": SubFormat.ASS}
EXTENSIONS_READ: Final = {**EXTENSIONS, ".ssa": SubFormat.ASS}


class SubtitleFileError(InputError):
    """A subtitle file that can't be read (or written)."""


@dataclass(frozen=True, slots=True)
class Cue:
    """One subtitle line: shown from *start* to *end* (milliseconds)."""

    start: int
    end: int
    text: str  # its rows separated by "\n"; formatting tags kept as written
    #: SRT: (what follows the times,); WebVTT: (identifier, cue settings);
    #: ASS: every field of the event as written (Layer, Style, margins...)
    extra: tuple[str, ...] = ()
    #: kept as they are just before this line: ASS comments, WebVTT notes and styles
    before: tuple[str, ...] = ()
    source: str = ""  # the line as read: written again while its times and text are unchanged
    read_as: tuple[int, int, str] | None = None

    @property
    def duration(self) -> int:
        return self.end - self.start

    @property
    def untouched(self) -> bool:
        return bool(self.source) and self.read_as == (self.start, self.end, self.text)


def cue(start: int, end: int, text: str, extra: tuple[str, ...] = ()) -> Cue:
    """A new line (nothing read from a file)."""
    return Cue(start, end, text, extra)


@dataclass(frozen=True, slots=True)
class SubDoc:
    fmt: SubFormat
    cues: tuple[Cue, ...] = ()
    head: str = ""  # ASS: everything up to the events' Format line; WebVTT: its header
    tail: str = ""  # after the last line (ASS: the sections that follow; WebVTT: notes)
    fields: tuple[str, ...] = ()  # ASS: the events' Format (Layer, Start, End, Style...)
    short_times: bool = False  # WebVTT written as mm:ss.ttt (the file was)
    ending: str = "\n"  # the newlines the file ends with

    def with_cues(self, cues: tuple[Cue, ...] | list[Cue]) -> SubDoc:
        return replace(self, cues=tuple(cues))


@dataclass(frozen=True, slots=True)
class TextForm:
    """How a file's text was stored: written back the same way."""

    encoding: str = "utf-8"
    bom: bool = False
    newline: str = "\n"


@dataclass(frozen=True, slots=True)
class Loaded:
    doc: SubDoc
    form: TextForm


def format_of(path: str) -> SubFormat | None:
    return EXTENSIONS_READ.get(os.path.splitext(path)[1].lower())


# ── Times ────────────────────────────────────────────────────────────────────

_TIME = r"(?:(\d+):)?(\d{1,2}):(\d{1,2})[,.:](\d{1,3})"
_SRT_TIMING = re.compile(rf"^\s*{_TIME}\s*-->\s*{_TIME}(.*)$")
_VTT_TIMING = re.compile(rf"^\s*{_TIME}\s+-->\s+{_TIME}(.*)$")


def _ms(h: str | None, m: str, s: str, frac: str) -> int:
    return (int(h or 0) * 3600 + int(m) * 60 + int(s)) * 1000 + round(
        int(frac) * 1000 / 10 ** len(frac)
    )


def srt_time(ms: int) -> str:
    return f"{Timecode(max(0, ms)):H.3}".replace(".", ",")


def vtt_time(ms: int, short: bool = False) -> str:
    return f"{Timecode(max(0, ms)):{'.3' if short else 'H.3'}}"


def ass_time(ms: int) -> str:
    return f"{Timecode(max(0, ms)):ass}"


# ── SRT ──────────────────────────────────────────────────────────────────────


def _parse_srt(text: str) -> SubDoc:
    """Every timing line starts a subtitle; its text runs to the next one (less
    that one's number), so a stray blank line inside a subtitle is kept."""
    lines = text.split("\n")
    timings = [i for i, line in enumerate(lines) if _SRT_TIMING.match(line)]
    cues: list[Cue] = []
    for k, i in enumerate(timings):
        stop = timings[k + 1] if k + 1 < len(timings) else len(lines)
        if k + 1 < len(timings) and stop - 1 > i and lines[stop - 1].strip().isdigit():
            stop -= 1  # the next subtitle's number
        body = lines[i + 1 : stop]
        while body and not body[-1].strip():
            body.pop()
        while body and not body[0].strip():
            body.pop(0)
        m = _SRT_TIMING.match(lines[i])
        assert m is not None
        g = m.groups()
        start, end = _ms(*g[0:4]), _ms(*g[4:8])
        rest = g[8].rstrip()
        cues.append(Cue(start, end, "\n".join(body), (rest,) if rest else ()))
    return SubDoc(SubFormat.SRT, tuple(cues))


def _srt_text(text: str) -> str:
    """No empty rows: in SRT an empty row ends the subtitle."""
    return "\n".join(row for row in text.split("\n") if row.strip())


def _render_srt(doc: SubDoc) -> str:
    blocks: list[str] = []
    for n, c in enumerate(doc.cues, 1):
        rest = c.extra[0] if c.extra else ""
        timing = f"{srt_time(c.start)} --> {srt_time(c.end)}{rest}"
        blocks.append("\n".join(x for x in (str(n), timing, _srt_text(c.text)) if x))
    return "\n\n".join(blocks)


# ── WebVTT ───────────────────────────────────────────────────────────────────


def _blocks(text: str) -> list[str]:
    return [b for b in re.split(r"\n[ \t]*\n", text.strip("\n")) if b.strip()]


def _vtt_cue(block: str) -> tuple[Cue, bool] | None:
    """(the cue, whether its times were written short) - None for a block that isn't one."""
    lines = block.split("\n")
    at = 0 if "-->" in lines[0] else 1 if len(lines) > 1 and "-->" in lines[1] else -1
    if at < 0:
        return None
    m = _VTT_TIMING.match(lines[at])
    if m is None:
        return None
    g = m.groups()
    start, end = _ms(*g[0:4]), _ms(*g[4:8])
    ident = lines[0] if at == 1 else ""
    text = "\n".join(lines[at + 1 :])
    found = Cue(start, end, text, (ident, g[8].strip()), (), block, (start, end, text))
    return found, g[0] is None


def _parse_vtt(text: str) -> SubDoc:
    blocks = _blocks(text)
    head = "WEBVTT"
    if blocks and blocks[0].lstrip().startswith("WEBVTT"):
        head = blocks.pop(0)
    cues: list[Cue] = []
    waiting: list[str] = []  # notes, styles and regions before the next cue
    short = False
    for block in blocks:
        read = _vtt_cue(block)
        if read is None:
            waiting.append(block)
            continue
        found, was_short = read
        short = short or was_short
        cues.append(replace(found, before=tuple(waiting)))
        waiting = []
    return SubDoc(SubFormat.VTT, tuple(cues), head, "\n\n".join(waiting), short_times=short)


def _render_vtt(doc: SubDoc) -> str:
    blocks = [doc.head or "WEBVTT"]
    for c in doc.cues:
        blocks += c.before
        if c.untouched:
            blocks.append(c.source)
            continue
        ident, settings = (*c.extra, "", "")[:2]
        timing = f"{vtt_time(c.start, doc.short_times)} --> {vtt_time(c.end, doc.short_times)}"
        timing += f" {settings}" if settings else ""
        blocks.append("\n".join(x for x in (ident, timing, _srt_text(c.text)) if x))
    if doc.tail:
        blocks.append(doc.tail)
    return "\n\n".join(blocks)


# ── ASS / SSA ────────────────────────────────────────────────────────────────

#: the events' fields when a file doesn't say (ASS v4+)
ASS_FIELDS: Final = (
    "Layer",
    "Start",
    "End",
    "Style",
    "Name",
    "MarginL",
    "MarginR",
    "MarginV",
    "Effect",
    "Text",
)
_ASS_DEFAULTS: Final = {"Layer": "0", "Marked": "Marked=0", "Style": "Default"}
_MARGINS: Final = ("MarginL", "MarginR", "MarginV")


def _ass_display(text: str) -> str:
    return text.replace("\\N", "\n")


def _ass_written(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\n", "\\N")


def _field_index(fields: tuple[str, ...], name: str) -> int:
    lowered = [f.lower() for f in fields]
    return lowered.index(name.lower()) if name.lower() in lowered else -1


def _ass_event(line: str, fields: tuple[str, ...]) -> Cue | None:
    values = tuple(v for v in line.split(":", 1)[1].lstrip().split(",", len(fields) - 1))
    if len(values) != len(fields):
        return None
    i_start, i_end = _field_index(fields, "Start"), _field_index(fields, "End")
    m_start = re.fullmatch(_TIME, values[i_start].strip()) if i_start >= 0 else None
    m_end = re.fullmatch(_TIME, values[i_end].strip()) if i_end >= 0 else None
    if m_start is None or m_end is None:
        return None
    start, end = _ms(*m_start.groups()), _ms(*m_end.groups())
    text = _ass_display(values[-1])
    return Cue(start, end, text, values, (), line, (start, end, text))


def _split_ass(lines: list[str]) -> tuple[int, int, int]:
    """(the [Events] heading, its Format line or -1, the line after the section)."""
    events = next((i for i, x in enumerate(lines) if x.strip().lower() == "[events]"), -1)
    if events < 0:
        raise SubtitleFileError(t("subtitle_editor.no_events"))
    end = next(
        (i for i in range(events + 1, len(lines)) if lines[i].lstrip().startswith("[")),
        len(lines),
    )
    fmt = next(
        (i for i in range(events + 1, end) if lines[i].lower().startswith("format:")),
        -1,
    )
    return events, fmt, end


def _parse_ass(text: str) -> SubDoc:
    lines = text.split("\n")
    events, fmt, end = _split_ass(lines)
    if fmt >= 0:
        fields = tuple(f.strip() for f in lines[fmt].split(":", 1)[1].split(","))
        head_end = fmt + 1
    else:
        fields, head_end = ASS_FIELDS, events + 1
    cues: list[Cue] = []
    waiting: list[str] = []
    for line in lines[head_end:end]:
        found = _ass_event(line, fields) if line.startswith("Dialogue:") else None
        if found is None:
            waiting.append(line)  # comments, empty lines, pictures, sounds...
            continue
        cues.append(replace(found, before=tuple(waiting)))
        waiting = []
    head = "\n".join(lines[:head_end])
    if fmt < 0:
        head += "\nFormat: " + ", ".join(fields)
    tail = "\n".join(waiting + lines[end:])
    return SubDoc(SubFormat.ASS, tuple(cues), head, tail, fields)


def _ass_line(c: Cue, fields: tuple[str, ...]) -> str:
    values = list(c.extra) if len(c.extra) == len(fields) else []
    if not values:
        values = [
            _ASS_DEFAULTS.get(f, "0" if f in _MARGINS else "") for f in fields
        ]  # a line made here
    for name, value in (("Start", ass_time(c.start)), ("End", ass_time(c.end))):
        i = _field_index(fields, name)
        if i >= 0:
            values[i] = value
    values[-1] = _ass_written(c.text)
    return "Dialogue: " + ",".join(values)


def _render_ass(doc: SubDoc) -> str:
    fields = doc.fields or ASS_FIELDS
    out = [doc.head]
    for c in doc.cues:
        out += c.before
        out.append(c.source if c.untouched else _ass_line(c, fields))
    if doc.tail:
        out.append(doc.tail)
    return "\n".join(out)


# ── Text in, text out ────────────────────────────────────────────────────────


def parse(text: str, fmt: SubFormat) -> SubDoc:
    """*text* (any line endings) as a document."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿")
    ending = text[len(text.rstrip("\n")) :]
    doc = {SubFormat.SRT: _parse_srt, SubFormat.VTT: _parse_vtt, SubFormat.ASS: _parse_ass}[fmt](
        text
    )
    return replace(doc, ending=ending)


def render(doc: SubDoc) -> str:
    """The document as text ("\\n" line endings)."""
    body = {SubFormat.SRT: _render_srt, SubFormat.VTT: _render_vtt, SubFormat.ASS: _render_ass}[
        doc.fmt
    ](doc)
    return body.rstrip("\n") + (doc.ending or "\n")


# ── Files ────────────────────────────────────────────────────────────────────


def read(path: str) -> Loaded:
    """The subtitle file at *path* (SRT, VTT, ASS or SSA), whatever its encoding."""
    fmt = format_of(path)
    if fmt is None:
        raise SubtitleFileError(t("subtitle_editor.not_a_subtitle_file"))
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as exc:
        raise SubtitleFileError(t("subtitle_editor.cant_read", error=exc.strerror or exc)) from exc
    decoded: Decoded = decode_subtitle_bytes(raw)
    newline = "\r\n" if "\r\n" in decoded.text else "\n"
    form = TextForm(decoded.encoding, decoded.bom, newline)
    return Loaded(parse(decoded.text, fmt), form)


_BOMS: Final = {"utf-8": b"\xef\xbb\xbf", "utf-16-le": b"\xff\xfe", "utf-16-be": b"\xfe\xff"}


def encode(doc: SubDoc, form: TextForm) -> tuple[bytes, TextForm]:
    """The bytes of *doc* written the way *form* says - and the form used: UTF-8
    (with the same line endings) when the old encoding can't hold the text."""
    text = render(doc).replace("\n", form.newline)
    try:
        data = text.encode(form.encoding)
    except (UnicodeEncodeError, LookupError):
        form = TextForm("utf-8", form.bom, form.newline)
        data = text.encode("utf-8")
    bom = _BOMS.get(form.encoding.lower().replace("_", "-"), b"") if form.bom else b""
    return bom + data, form


def save(path: str, doc: SubDoc, form: TextForm) -> TextForm:
    """Write *doc* to *path* (replaced in one step: a failed save leaves the old
    file); returns the form it was written in."""
    data, used = encode(doc, form)
    tmp = path + ".part"
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except OSError as exc:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise SubtitleFileError(t("subtitle_editor.cant_save", error=exc.strerror or exc)) from exc
    return used


# ── Another format (Save As) ─────────────────────────────────────────────────

#: a new ASS file's script info and style (FFmpeg's own, for subtitles made from SRT)
ASS_HEAD: Final = (
    "[Script Info]\n"
    "ScriptType: v4.00+\n"
    "PlayResX: 384\n"
    "PlayResY: 288\n"
    "ScaledBorderAndShadow: yes\n"
    "\n"
    "[V4+ Styles]\n"
    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
    "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
    "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
    "Style: Default,Arial,16,&Hffffff,&Hffffff,&H0,&H0,0,0,0,0,100,100,0,0,1,1,0,2,10,10,10,0\n"
    "\n"
    "[Events]\n"
    "Format: " + ", ".join(ASS_FIELDS)
)

_HTML_STYLE = re.compile(r"<(/?)([ibu])>", re.I)
_ANY_TAG = re.compile(r"<[^>\n]*>")
_ASS_BLOCK = re.compile(r"\{([^}]*)\}")
_ASS_STYLE = re.compile(r"\\([ibu])([01])")
_ASS_DRAWING = re.compile(r"\{[^}]*\\p[1-9][^}]*\}.*?(?:\{[^}]*\\p0[^}]*\}|$)", re.S)


def _html_to_ass(text: str) -> str:
    text = _HTML_STYLE.sub(lambda m: f"{{\\{m[2].lower()}{0 if m[1] else 1}}}", text)
    return _ANY_TAG.sub("", text)


def _ass_tags_to_html(block: re.Match[str]) -> str:
    return "".join(f"<{'' if on == '1' else '/'}{k}>" for k, on in _ASS_STYLE.findall(block[1]))


def _ass_to_html(text: str) -> str:
    text = _ASS_DRAWING.sub("", text)
    text = _ASS_BLOCK.sub(_ass_tags_to_html, text)
    return text.replace("\\h", " ").replace("\\n", " ")


def _plain_tags(text: str) -> str:
    """WebVTT text for SRT (and back): only <i>, <b> and <u> survive."""
    keep = _HTML_STYLE.sub(lambda m: f"\0{m[1]}{m[2].lower()}\1", text)
    return _ANY_TAG.sub("", keep).replace("\0", "<").replace("\1", ">")


def _converted_text(text: str, src: SubFormat, dst: SubFormat) -> str:
    if src is SubFormat.ASS:
        text = _ass_to_html(text)
    elif dst is not src:
        text = _plain_tags(text)
    return _html_to_ass(text) if dst is SubFormat.ASS and src is not SubFormat.ASS else text


def convert(doc: SubDoc, fmt: SubFormat) -> SubDoc:
    """*doc* as *fmt*: its times and words; formatting kept where the new format
    has it (italic, bold, underline), the rest of the old file's details left behind."""
    if fmt is doc.fmt:
        return doc
    texts = [_converted_text(c.text, doc.fmt, fmt) for c in doc.cues]
    cues = tuple(  # ASS drawings (shapes, no words) are left out
        Cue(c.start, c.end, text)
        for c, text in zip(doc.cues, texts, strict=True)
        if text.strip() or not c.text.strip()
    )
    if fmt is SubFormat.ASS:
        return SubDoc(fmt, cues, ASS_HEAD, "", ASS_FIELDS)
    if fmt is SubFormat.VTT:
        return SubDoc(fmt, cues, "WEBVTT")
    return SubDoc(fmt, cues)
