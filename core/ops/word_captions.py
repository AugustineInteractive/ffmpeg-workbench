"""
core/ops/word_captions.py - animated word-by-word captions (TikTok / Reels
style) for Auto-Subtitles (gui/pages/social/auto_subs/) and the command line.

whisper.cpp's word times (core/ops/karaoke.py reads them) are cut into short
captions of a few words, and each caption is written to an ASS script in one
of four styles:

* ``highlight`` - the whole caption shows; the word being spoken lights up in
  the highlight colour and grows a little.
* ``pop`` - words appear one by one as they're spoken, each popping in.
* ``karaoke`` - the colour sweeps through the words as they're said.
* ``single`` - one word at a time, big, in the middle, popping in.

libass draws it when the script is burned in (core/ass.py, ``subtitles=``).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from core import ass
from core.ops.karaoke import Line, Word

STYLES = ("highlight", "pop", "karaoke", "single")
POSITIONS = {"bottom": 2, "middle": 5, "top": 8}  # ASS numpad alignment


@dataclass(frozen=True, slots=True, kw_only=True)
class CaptionStyle:
    style: str = "highlight"
    font: str = "Montserrat"
    size: int = 72  # at 1080 lines high
    colour: str = "#FFFFFF"
    highlight: str = "#FFE033"
    outline: str = "#000000"
    position: str = "bottom"
    words: int = 3  # words per caption (1 for "single")
    caps: bool = True


def groups(lines: Sequence[Line], per: int) -> list[list[Word]]:
    """The words in captions of at most *per*, never across a sentence's line
    (a line from whisper is a sentence or a phrase) or a pause of 0.6 s."""
    out: list[list[Word]] = []
    for line in lines:
        cur: list[Word] = []
        for w in line.words:
            if cur and (len(cur) >= per or w.start - cur[-1].end > 0.6):
                out.append(cur)
                cur = []
            cur.append(w)
        if cur:
            out.append(cur)
    return out


def _word(w: Word, caps: bool) -> str:
    text = w.word.strip()
    return ass.escape(text.upper() if caps else text)


def _end_of(group: Sequence[Word], nxt: Sequence[Word] | None) -> float:
    """A caption stays until the next one starts (up to 0.8 s after its last word)."""
    end = group[-1].end
    if nxt is not None:
        return min(nxt[0].start, end + 0.8)
    return end + 0.5


def _highlight(sc: ass.Script, group: Sequence[Word], end: float, cs: CaptionStyle) -> None:
    hi = ass.colour(cs.highlight)
    for i, w in enumerate(group):
        a = w.start if i else group[0].start
        b = group[i + 1].start if i + 1 < len(group) else end
        parts = [
            f"{{\\1c{hi}\\fscx112\\fscy112}}{_word(x, cs.caps)}{{\\r}}"
            if j == i
            else _word(x, cs.caps)
            for j, x in enumerate(group)
        ]
        sc.add(a, b, " ".join(parts), "Words")


def _pop(sc: ass.Script, group: Sequence[Word], end: float, cs: CaptionStyle) -> None:
    hi = ass.colour(cs.highlight)
    t0 = group[0].start
    parts: list[str] = []
    for w in group:
        at = round((w.start - t0) * 1000)
        # hidden until spoken (keeps its place, at its own size), then a quick pop
        parts.append(
            f"{{\\alpha&HFF&\\t({at},{at + 1},\\alpha&H00&)\\1c{hi}"
            f"\\t({at},{at + 90},\\fscx118\\fscy118)\\t({at + 90},{at + 180},\\fscx100\\fscy100)"
            f"\\t({at + 220},{at + 280},\\1c{ass.colour(cs.colour)})}}{_word(w, cs.caps)}"
        )
    sc.add(t0, end, " ".join(parts), "Words")


def _karaoke(sc: ass.Script, group: Sequence[Word], end: float, cs: CaptionStyle) -> None:
    # \1c fills in as the sweep passes (sung), \2c is the colour before it
    parts = [f"{{\\1c{ass.colour(cs.highlight)}\\2c{ass.colour(cs.colour)}}}"]
    prev = group[0].start
    for i, w in enumerate(group):
        gap = max(0, round((w.start - prev) * 100))
        if gap:
            parts.append(f"{{\\kf{gap}}}")
        lead = "" if i == 0 else " "
        parts.append(f"{{\\kf{max(1, round((w.end - w.start) * 100))}}}{lead}{_word(w, cs.caps)}")
        prev = w.end
    sc.add(group[0].start, end, "".join(parts), "Words")


def _single(sc: ass.Script, words: Sequence[Word], cs: CaptionStyle) -> None:
    hi = ass.colour(cs.highlight)
    for i, w in enumerate(words):
        end = min(words[i + 1].start, w.end + 0.6) if i + 1 < len(words) else w.end + 0.4
        text = (
            f"{{\\fscx60\\fscy60\\t(0,110,\\fscx115\\fscy115)\\t(110,180,\\fscx100\\fscy100)"
            f"\\1c{hi if i % 2 else ass.colour(cs.colour)}}}{_word(w, cs.caps)}"
        )
        sc.add(w.start, max(end, w.start + 0.15), text, "Words")


def script(lines: Sequence[Line], size: tuple[int, int], cs: CaptionStyle) -> ass.Script:
    """The ASS script for a *size* video."""
    w, h = size
    scale = h / 1080
    sc = ass.Script(w, h, wrap_style=0)  # a long caption wraps rather than runs off the edge
    sc.style(
        ass.Style(
            "Words",
            font=cs.font,
            size=round(cs.size * scale * (1.4 if cs.style == "single" else 1.0)),
            colour=cs.colour,
            outline_colour=cs.outline,
            back_colour="#000000",
            back_alpha=0.4,
            bold=True,
            outline=round(5 * scale, 1),
            shadow=round(2 * scale, 1),
            alignment=5 if cs.style == "single" else POSITIONS.get(cs.position, 2),
            margin_l=round(60 * scale),
            margin_r=round(60 * scale),
            margin_v=round(140 * scale),
        )
    )
    if cs.style == "single":
        _single(sc, [x for line in lines for x in line.words], cs)
        return sc
    caps = groups(lines, max(1, cs.words))
    draw = {"pop": _pop, "karaoke": _karaoke}.get(cs.style, _highlight)
    for i, group in enumerate(caps):
        draw(sc, group, _end_of(group, caps[i + 1] if i + 1 < len(caps) else None), cs)
    return sc
