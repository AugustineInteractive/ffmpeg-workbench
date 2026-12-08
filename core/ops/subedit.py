"""
core/ops/subedit.py - the Subtitle Editor's edits (gui/pages/social/subtitle_editor/):
changing a line's words or times, adding, deleting, splitting and joining
lines, moving a part (or all) of them earlier or later; undo / redo; whether
there are unsaved changes; and the preview that draws them on the video.

Every edit is a plain function from a :class:`~core.subdoc.SubDoc` to a new
one, so undo is keeping the old documents (they share their unchanged lines).
Times are whole milliseconds.  Rows are the lines' positions in the list.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Final

from core import ass, subdoc
from core import filters as fl
from core.errors import InputError
from core.i18n import t
from core.ops.subtitles import force_style
from core.subdoc import Cue, SubDoc, SubFormat, TextForm, cue

NEW_LENGTH: Final = 2000  # how long a new line lasts (ms), when nothing follows soon
MIN_LENGTH: Final = 100  # the shortest a line split in two may become (ms)
MAX_SHIFT: Final = 3_600_000  # the furthest lines are moved at once (ms)


def _ms_text(ms: int) -> str:
    return f"{ms / 1000:.3f}".rstrip("0").rstrip(".")


# ── Looking at the lines ─────────────────────────────────────────────────────


def _lane(doc: SubDoc, c: Cue) -> tuple[str, ...]:
    """Lines in different lanes may overlap on purpose: an ASS file's other
    styles and layers (signs over dialogue)."""
    if doc.fmt is not SubFormat.ASS or len(c.extra) != len(doc.fields):
        return ()
    names = [f.lower() for f in doc.fields]
    return tuple(c.extra[names.index(k)] for k in ("layer", "style") if k in names)


def overlapping(doc: SubDoc) -> frozenset[int]:
    """Rows of lines shown at the same time as another line of their lane."""
    found: set[int] = set()
    lanes: dict[tuple[str, ...], list[int]] = {}
    for row, c in enumerate(doc.cues):
        lanes.setdefault(_lane(doc, c), []).append(row)
    for rows in lanes.values():
        rows.sort(key=lambda r: (doc.cues[r].start, doc.cues[r].end))
        latest_end, latest_row = -1, -1
        for row in rows:
            c = doc.cues[row]
            if c.start < latest_end:
                found.update((row, latest_row))
            if c.end > latest_end:
                latest_end, latest_row = c.end, row
    return frozenset(found)


def row_at(doc: SubDoc, ms: int) -> int | None:
    """The first line shown at *ms*."""
    return next((r for r, c in enumerate(doc.cues) if c.start <= ms < c.end), None)


def _check_row(doc: SubDoc, row: int) -> Cue:
    if not 0 <= row < len(doc.cues):
        raise InputError(t("subtitle_editor.choose_a_line"))
    return doc.cues[row]


def _put(doc: SubDoc, row: int, *new: Cue, count: int = 1) -> SubDoc:
    """*doc* with the *count* lines from *row* replaced by *new*."""
    cues = list(doc.cues)
    cues[row : row + count] = new
    return doc.with_cues(cues)


# ── Changing one line ────────────────────────────────────────────────────────


def set_text(doc: SubDoc, row: int, text: str) -> SubDoc:
    c = _check_row(doc, row)
    text = text.replace("\r\n", "\n").rstrip("\n")
    return doc if text == c.text else _put(doc, row, replace(c, text=text))


def set_times(doc: SubDoc, row: int, start: int, end: int) -> SubDoc:
    """The line at *row* shown from *start* to *end* (InputError unless end > start >= 0)."""
    c = _check_row(doc, row)
    if start < 0 or end <= start:
        raise InputError(t("subtitle_editor.end_after_start"))
    if (start, end) == (c.start, c.end):
        return doc
    return _put(doc, row, replace(c, start=start, end=end))


# ── Adding, deleting, splitting and joining ──────────────────────────────────


def add_after(doc: SubDoc, row: int | None) -> tuple[SubDoc, int]:
    """A new, empty line after *row* (after the last line when None), starting
    where that one ends and lasting until the next one starts (at most
    :data:`NEW_LENGTH`; that long if the next starts at once).  It takes its
    look (an ASS style, layer...) from the line it follows.  Returns the
    document and the new line's row."""
    cues = doc.cues
    at = len(cues) - 1 if row is None else row
    prev = cues[at] if 0 <= at < len(cues) else None
    start = prev.end if prev is not None else 0
    nxt = cues[at + 1] if at + 1 < len(cues) else None
    room = nxt.start - start if nxt is not None else NEW_LENGTH
    length = min(NEW_LENGTH, room) if room >= 5 * MIN_LENGTH else NEW_LENGTH
    extra = prev.extra if prev is not None and doc.fmt is SubFormat.ASS else ()
    if doc.fmt is SubFormat.VTT and prev is not None:
        extra = ("", prev.extra[1] if len(prev.extra) > 1 else "")  # its settings, not its id
    new = cue(start, start + length, "", extra)
    return _put(doc, at + 1, new, count=0), at + 1


def delete(doc: SubDoc, rows: Iterable[int]) -> SubDoc:
    """*doc* without the lines at *rows*; what was kept before them (comments,
    notes) moves to the next line left, or the end."""
    gone = set(rows)
    kept: list[Cue] = []
    orphans: list[str] = []
    for row, c in enumerate(doc.cues):
        if row in gone:
            orphans += c.before
            continue
        if orphans:
            c = replace(c, before=(*orphans, *c.before))
            orphans = []
        kept.append(c)
    tail = doc.tail
    if orphans:
        sep = "\n\n" if doc.fmt is SubFormat.VTT else "\n"
        tail = sep.join([*orphans, tail] if tail else orphans)
    return replace(doc, cues=tuple(kept), tail=tail)


_LEADING_TAGS = re.compile(r"^(?:\{[^}]*\})+")


def _outside_braces(text: str) -> list[int]:
    """Positions in *text* that aren't inside an ASS {...} block."""
    depth, out = 0, list[int]()
    for i, ch in enumerate(text):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        elif not depth:
            out.append(i)
    return out


def split_text(text: str) -> tuple[str, str]:
    """*text* in two halves: at the row break nearest its middle, else at the
    space nearest it (never inside an ASS {...} tag).  Leading ASS tags
    ({\\an8}, {\\i1}...) start both halves."""
    lead_m = _LEADING_TAGS.match(text)
    lead = lead_m.group(0) if lead_m else ""
    body = text[len(lead) :]
    mid = len(body) / 2
    free = set(_outside_braces(body))
    for sep in ("\n", " "):
        cuts = [i for i, ch in enumerate(body) if ch == sep and i in free]
        if cuts:
            i = min(cuts, key=lambda c: _cut_cost(body, c, mid))
            return lead + body[:i].rstrip(), lead + body[i + 1 :].lstrip()
    return text, ""


def _cut_cost(body: str, at: int, mid: float) -> float:
    """How far from the middle a cut is; a cut after punctuation counts as nearer."""
    after_mark = at > 0 and body[at - 1] in ",.;:!?…-–—"
    return abs(at - mid) - (len(body) / 4 if after_mark else 0)


def split(doc: SubDoc, row: int, at: int | None = None) -> SubDoc:
    """The line at *row* as two: split at *at* (ms) when that is inside it,
    else where its words split (each half's time in proportion to its words)."""
    c = _check_row(doc, row)
    if c.duration < 2 * MIN_LENGTH:
        raise InputError(t("subtitle_editor.too_short_to_split"))
    first, second = split_text(c.text)
    if at is None or not c.start + MIN_LENGTH <= at <= c.end - MIN_LENGTH:
        share = len(first) / max(1, len(first) + len(second)) if second else 0.5
        at = c.start + round(c.duration * share)
        at = min(max(at, c.start + MIN_LENGTH), c.end - MIN_LENGTH)
    a = replace(c, end=at, text=first)
    b = replace(c, start=at, text=second, before=(), source="", read_as=None)
    if doc.fmt is SubFormat.VTT and c.extra and c.extra[0]:
        b = replace(b, extra=("", *c.extra[1:]))  # an identifier is the first half's
    return _put(doc, row, a, b)


def join(doc: SubDoc, rows: Sequence[int]) -> tuple[SubDoc, int]:
    """The lines at *rows* (next to each other; one row: it and the next) as one,
    shown from the first's start to the last's end, their words one under the
    other.  Returns the document and the joined line's row."""
    picked = sorted(set(rows))
    if len(picked) == 1:
        picked.append(picked[0] + 1)
    first, last = picked[0], picked[-1]
    if first < 0 or last >= len(doc.cues) or last - first + 1 != len(picked):
        raise InputError(t("subtitle_editor.join_next_to_each_other"))
    parts = doc.cues[first : last + 1]
    before = tuple(x for c in parts for x in c.before)
    text = "\n".join(c.text for c in parts if c.text.strip())
    joined = replace(
        parts[0],
        start=min(c.start for c in parts),
        end=max(c.end for c in parts),
        text=text,
        before=before,
    )
    return _put(doc, first, joined, count=len(parts)), first


def shift(doc: SubDoc, rows: Iterable[int] | None, by: int) -> SubDoc:
    """The lines at *rows* (all when None) *by* ms later (earlier when negative).
    InputError when one would start before 0:00 (saying how far they can go)."""
    picked = set(range(len(doc.cues))) if rows is None else set(rows)
    if not picked or not by:
        return doc
    if abs(by) > MAX_SHIFT:
        raise InputError(t("subtitle_editor.shift_too_far", hours=MAX_SHIFT // 3_600_000))
    earliest = min(doc.cues[r].start for r in picked)
    if earliest + by < 0:
        raise InputError(t("subtitle_editor.shift_before_start", seconds=_ms_text(earliest)))
    return doc.with_cues(
        [
            replace(c, start=c.start + by, end=c.end + by) if r in picked else c
            for r, c in enumerate(doc.cues)
        ]
    )


def rows_to_shift(scope: str, selected: Sequence[int], count: int) -> list[int] | None:
    """Which rows a shift moves: "selected", "from_here" (the first selected to
    the end) or "all" (None).  InputError when nothing is selected for the first two."""
    if scope == "all":
        return None
    if not selected:
        raise InputError(t("subtitle_editor.choose_lines_to_move"))
    if scope == "from_here":
        return list(range(min(selected), count))
    return sorted(selected)


# ── Undo and redo ────────────────────────────────────────────────────────────


class History:
    """The document now, the ones before it (undo) and after it (redo).

    Typing in one box makes many small changes: changes with the same *tag*
    in a row are one step.  :attr:`unsaved` compares with the version saved
    last, so undoing back to it is "saved" again."""

    def __init__(self, doc: SubDoc) -> None:
        self._now: tuple[int, SubDoc] = (0, doc)
        self._back: list[tuple[int, SubDoc]] = []
        self._ahead: list[tuple[int, SubDoc]] = []
        self._tag: object = None
        self._next_id = 1
        self._saved_id: int | None = 0

    @property
    def doc(self) -> SubDoc:
        return self._now[1]

    def change(self, doc: SubDoc, tag: object = None) -> bool:
        """Make *doc* the document; False (nothing remembered) when it is the same one."""
        if doc is self.doc:
            return False
        if tag is None or tag != self._tag:
            self._back.append(self._now)
        self._now = (self._next_id, doc)
        self._next_id += 1
        self._ahead.clear()
        self._tag = tag
        return True

    def end_typing(self) -> None:
        """The next change is a step of its own, even with the same tag."""
        self._tag = None

    @property
    def can_undo(self) -> bool:
        return bool(self._back)

    @property
    def can_redo(self) -> bool:
        return bool(self._ahead)

    def undo(self) -> bool:
        if not self._back:
            return False
        self._ahead.append(self._now)
        self._now = self._back.pop()
        self._tag = None
        return True

    def redo(self) -> bool:
        if not self._ahead:
            return False
        self._back.append(self._now)
        self._now = self._ahead.pop()
        self._tag = None
        return True

    def mark_saved(self) -> None:
        self._saved_id = self._now[0]
        self._tag = None

    @property
    def unsaved(self) -> bool:
        return self._now[0] != self._saved_id


# ── Saving ───────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Opened:
    """A subtitle file being edited: where it is and how its text is stored."""

    path: str
    form: TextForm


def save_to(doc: SubDoc, path: str, form: TextForm) -> tuple[SubDoc, Opened]:
    """Write *doc* to *path* in the format its extension names (converted when
    that is another one: Save As).  Returns the document as written and the
    file it is now - its encoding UTF-8 if the old one couldn't hold the text."""
    fmt = subdoc.format_of(path)
    if fmt is None:
        raise InputError(t("subtitle_editor.save_as_which_format"))
    out = subdoc.convert(doc, fmt)
    used = subdoc.save(path, out, form)
    return out, Opened(path, used)


# ── The preview ──────────────────────────────────────────────────────────────


def preview_filter(path: str) -> str:
    """The filter that draws the subtitle file *path* on the picture: an ASS
    file in its own styles; SRT and WebVTT as the Hard-Subber draws them by default."""
    if os.path.splitext(path)[1].lower() in (".ass", ".ssa"):
        return fl.subtitles_filter(path, fonts_dir=ass.fonts_dir())
    style = force_style(
        font="Open Sans",
        size=22,
        colour="#FFFFFF",
        outline_colour="#000000",
        outline=2.0,
        box=False,
        position="bottom",
        margin=20,
    )
    return fl.subtitles_filter(path, force_style=style, fonts_dir=ass.fonts_dir())


def preview_moment(c: Cue) -> float:
    """Where in a line to show it (seconds): a little in, so it is surely on screen."""
    return (c.start + min(c.duration / 2, 500)) / 1000


# ── Files that go together ───────────────────────────────────────────────────

VIDEO_EXTS: Final = (".mp4", ".mkv", ".mov", ".webm", ".m4v", ".avi", ".wmv", ".ts", ".mpg")
SUBTITLE_EXTS: Final = (".srt", ".ass", ".ssa", ".vtt")


def _beside(path: str, exts: tuple[str, ...], *, longer: bool) -> str | None:
    """A file next to *path* with one of *exts*: the same name first, then (with
    *longer*) one with more after a dot - "film.en.srt" for "film.mkv" - or
    (without) the name before such a dot - "film.mkv" for "film.en.srt"."""
    folder, name = os.path.split(path)
    stem = os.path.splitext(name)[0]
    try:
        names = sorted(os.listdir(folder or "."))
    except OSError:
        return None
    found: list[tuple[int, str]] = []
    for other in names:
        base, ext = os.path.splitext(other)
        if ext.lower() not in exts or other == name:
            continue
        if base == stem:
            found.append((0, other))
        elif longer and base.startswith(stem + "."):
            found.append((1, other))
        elif not longer and stem.startswith(base + "."):
            found.append((len(stem) - len(base), other))
    return os.path.join(folder, min(found)[1]) if found else None


def video_beside(subtitles: str) -> str | None:
    """The video a subtitle file belongs with, when it sits next to it."""
    return _beside(subtitles, VIDEO_EXTS, longer=False)


def subtitles_beside(video: str) -> str | None:
    """A subtitle file next to *video* that belongs with it."""
    return _beside(video, SUBTITLE_EXTS, longer=True)
