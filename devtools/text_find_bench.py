"""
devtools/text_find_bench.py - how well the Text Blurrer's finder
(core/ops/text_find.py) finds real text, and how often it offers the picture
itself (leaves, grass, fur, gravel, water) as text.

    python devtools/text_find_bench.py [--bbb FILE] [--out DIR] [--only NAME]
        [--before OLD_text_find.py] [--quick | --smoke] [-v]

Clips are made with FFmpeg: textured backgrounds (generated - grass, foliage,
gravel, fur, water, cellular automata, a fractal zoom... - plus pieces of Big
Buck Bunny, and the whole film, when --bbb points at it) with text drawn over
them by drawtext: handles, titles, captions on a box, lower thirds, burnt-in
subtitles, small and faint watermarks, outlined and plain, in the app's own
fonts - and the same backgrounds with no text at all.  Where each piece of
text really is comes from drawing it alone on black.  Then every clip goes
through ``find(sample(...))`` and is scored:

    recall      pieces of text found (by a sure find / by any find)
    false       finds that cover no text (sure ones / all of them)

The film's own title and end credits count as neither.  --before compares
with another version of text_find.py on the same samples, e.g.
``git show <commit>:core/ops/text_find.py > /tmp/old.py``.

Clips and their samples are cached in --out (made once; the samples again
when sampling changes), so a rerun after changing text_find takes seconds.
``tests/test_text_find_bench.py`` runs the few small clips of --smoke.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import pickle
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import ffmpeg as ff
from core import proc
from core.ops import text_find as tf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = os.path.join(ROOT, "assets", "fonts")
W, H = 640, 360


@dataclass(frozen=True)
class Text:
    """One piece of text drawn over a clip (drawtext's options), shown start..end
    seconds (end None = to the end of the clip)."""

    text: str
    x: str
    y: str
    size: int = 28
    font: str = "Inter-Bold.ttf"
    color: str = "white"
    start: float = 0.0
    end: float | None = None
    border: int = 0
    border_color: str = "black"
    box: str = ""  # a box behind the text: its colour, e.g. black@0.5
    shadow: int = 0
    bar: str = ""  # a lower-third bar under it: "x:y:w:h:colour"

    def filters(self, text_file: str, timed: bool = True) -> str:
        opts = [
            f"fontfile='{_esc(os.path.join(FONTS, self.font))}'",
            f"textfile='{_esc(text_file)}'",
            f"x={self.x}",
            f"y={self.y}",
            f"fontsize={self.size}",
            f"fontcolor={self.color}",
        ]
        if self.border:
            opts += [f"borderw={self.border}", f"bordercolor={self.border_color}"]
        if self.box:
            opts += ["box=1", f"boxcolor={self.box}", "boxborderw=6"]
        if self.shadow:
            opts += [f"shadowx={self.shadow}", f"shadowy={self.shadow}", "shadowcolor=black@0.7"]
        enable = ""
        if timed and (self.start > 0 or self.end is not None):
            end = 1e9 if self.end is None else self.end
            enable = f":enable='between(t,{self.start},{end})'"
        out = "drawtext=" + ":".join(opts) + enable
        if self.bar:
            bx, by, bw, bh, colour = self.bar.split(":")
            out = f"drawbox=x={bx}:y={by}:w={bw}:h={bh}:color={colour}:t=fill{enable}," + out
        return out


#: a part of a clip: x, y, w, h (pixels), start, end (seconds)
Region = tuple[float, float, float, float, float, float]


@dataclass(frozen=True)
class Clip:
    """A background (an FFmpeg source graph, or a piece of a file) and its texts."""

    name: str
    source: str  # lavfi graph making W x H frames, or "file:PATH:START"
    duration: float
    texts: tuple[Text, ...] = ()
    kind: str = "generated"
    #: the picture's own text, neither a find nor a false find:
    #: (x, y, w, h pixels, start, end seconds of the clip)
    ignore: tuple[Region, ...] = ()


def _esc(path: str) -> str:
    return path.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


# ── backgrounds ─────────────────────────────────────────────────────────────

_HASH = "mod(abs(sin(X*12.9898+Y*78.233)*43758.5453),1)"  # a fixed random value per pixel


def _tint(r: float, g: float, b: float) -> str:
    return f"format=rgb24,colorchannelmixer=rr={r}:rg=0:rb=0:gr=0:gg={g}:gb=0:br=0:bg=0:bb={b}"


#: name -> lavfi graph (W x H, 25 fps); the "still" ones barely move (a tripod)
BACKGROUNDS: dict[str, str] = {
    # tall thin blades swaying a little: a meadow on a tripod
    "grass": f"perlin=s={W}x{H}:octaves=5:persistence=0.7:xscale=40:yscale=2:tscale=0.15:"
    f"random_mode=seed:seed=3,{_tint(0.45, 0.95, 0.3)}",
    # leaves: blotchy, drifting slowly (hand-held)
    "foliage": f"perlin=s={W + 40}x{H + 40}:octaves=7:persistence=0.75:xscale=8:yscale=8:"
    f"tscale=0.05:random_mode=seed:seed=7,{_tint(0.35, 0.85, 0.25)},"
    f"crop={W}:{H}:'20+15*sin(t*0.4)':'20+10*sin(t*0.3)'",
    # gravel: fixed specks, a slightly shaking camera
    "gravel": f"color=gray:s={W + 20}x{H + 20}:r=25,format=gray,geq=lum='40+180*{_HASH}',"
    f"gblur=sigma=1.3,format=rgb24,crop={W}:{H}:'10+3*sin(t*2.1)':'10+3*sin(t*1.7)'",
    # gravel on a tripod: nothing moves but the grain
    "gravel_still": f"color=gray:s={W}x{H}:r=25,format=gray,geq=lum='40+180*{_HASH}',"
    "gblur=sigma=1.6,noise=alls=6:allf=t,format=rgb24",
    # fur: streaks one way, a slow pan
    "fur": f"color=gray:s={W + 80}x{H}:r=25,format=gray,geq=lum='30+200*{_HASH}',"
    f"avgblur=sizeX=1:sizeY=9,{_tint(0.85, 0.6, 0.35)},crop={W}:{H}:'40+30*sin(t*0.25)':0",
    # water: always moving
    "water": f"perlin=s={W}x{H}:octaves=4:persistence=0.6:xscale=6:yscale=12:tscale=0.9:"
    f"random_mode=seed:seed=11,{_tint(0.2, 0.5, 0.95)}",
    "cellauto": f"cellauto=s={W}x{H}:rule=110:r=25:seed=7,format=rgb24",
    "life": f"life=s={W}x{H}:mold=10:ratio=0.12:r=25:seed=7:life_color=#90ff90:death_color=#203020:"
    "mold_color=#406040,format=rgb24",
    "mandelbrot": f"mandelbrot=s={W}x{H}:r=25:start_scale=1.5:end_scale=0.05,format=rgb24",
    "gradients": f"gradients=s={W}x{H}:r=25:n=5:speed=0.02:seed=5,format=rgb24",
    "noise": f"color=0x605040:s={W}x{H}:r=25,noise=alls=50:allf=t,format=rgb24",
}

# ── texts ───────────────────────────────────────────────────────────────────

HANDLE = Text("@meadow_tales", "w-tw-16", "h-th-14", 20, "Inter-Bold.ttf", "white@0.85")
HANDLE_DARK = Text("@field.notes", "16", "16", 18, "OpenSans-Bold.ttf", "black")
TITLE = Text(
    "SPRING IN THE VALLEY", "(w-tw)/2", "60", 46, "Anton.ttf", "yellow", 2.0, 9.0, shadow=3
)
TITLE_OUTLINED = Text(
    "The Long Walk Home", "(w-tw)/2", "(h-th)/2", 40, "Montserrat-Bold.ttf", "white", 3.0, 11.0, 3
)
CAPTION_BOX = Text(
    "Recorded on location, early May",
    "(w-tw)/2",
    "h-60",
    22,
    "Lato-Bold.ttf",
    "white",
    1.0,
    12.0,
    box="black@0.55",
)
LOWER_THIRD = Text(
    "Jane Doe - Gardener",
    "40",
    "h-82",
    24,
    "Poppins-Bold.ttf",
    "white",
    2.0,
    10.0,
    bar="30:ih-90:300:40:0x1060a0@0.85",
)
WATERMARK = Text("SAMPLE", "20", "20", 22, "BebasNeue.ttf", "white@0.5")
SMALL = Text("www.example.org", "w-tw-10", "10", 14, "OpenSans.ttf", "white")
DARK_TITLE = Text("Chapter Two", "30", "h-th-30", 34, "Raleway-Bold.ttf", "0x202020", 0.0, 8.0)
LOW_CONTRAST = Text(
    "quiet meadow", "(w-tw)/2", "h/2", 30, "Bangers.ttf", "0x70c060", 4.0, 13.0, 1, "0x305020"
)
BIG_LOGO_TEXT = Text("TV9", "w-tw-20", "20", 36, "Bungee.ttf", "white@0.7")
SUBS = (
    Text("Where are you going?", "(w-tw)/2", "h-50", 24, "Inter-Bold.ttf", "white", 1.0, 4.0, 2),
    Text("I'll be right back.", "(w-tw)/2", "h-50", 24, "Inter-Bold.ttf", "white", 4.5, 7.5, 2),
    Text(
        "Look at the trees over there!",
        "(w-tw)/2",
        "h-50",
        24,
        "Inter-Bold.ttf",
        "white",
        8.0,
        12.0,
        2,
    ),
)

#: texts drawn on each generated background in turn (one clip per set, plus one with none)
TEXT_SETS: dict[str, tuple[Text, ...]] = {
    "none": (),
    "handle+title": (HANDLE, TITLE),
    "caption+watermark": (CAPTION_BOX, WATERMARK, SMALL),
    "subs+lower": (*SUBS, HANDLE_DARK),
    "lowerthird+logo": (LOWER_THIRD, BIG_LOGO_TEXT),
    "outlined+dark": (TITLE_OUTLINED, DARK_TITLE),
    "lowcontrast+handle": (LOW_CONTRAST, HANDLE),
}

#: pieces of Big Buck Bunny (start seconds): meadows, trees, fur
BBB_AT = (24.0, 40.0, 62.0, 100.0, 150.0, 210.0, 300.0, 420.0)
#: the film's own text (x, y, w, h, start, end in the film): its title, and the
#: credits (all over the picture) from 488 s
BBB_TEXT: tuple[Region, ...] = (
    (120.0, 40.0, 400.0, 200.0, 19.0, 33.0),
    (0.0, 0.0, W, H, 488.0, 1e9),
)


#: a shot of each piece (start, end seconds of the clip: from one cut to the next)
BBB_SHOTS = {
    40.0: (7.8, 16.0),
    62.0: (1.8, 7.5),
    100.0: (4.0, 18.0),
    150.0: (6.0, 10.75),
    210.0: (3.75, 10.5),
    300.0: (5.2, 12.5),
}


def _one_shot(start: float, end: float) -> tuple[Text, ...]:
    """Texts shown for exactly one shot, as editors often time them: a subtitle,
    a place name, a plain caption."""
    return (
        Text("We should go now.", "(w-tw)/2", "h-48", 24, "Inter-Bold.ttf", "white", start, end, 2),
        Text(
            "Somewhere in the meadow",
            "24",
            "24",
            22,
            "Lato-Bold.ttf",
            "white",
            start,
            end,
            shadow=2,
        ),
        Text("Day three", "w-tw-24", "h/2", 26, "Montserrat-Bold.ttf", "yellow", start, end),
    )


def _bbb_text(at: float, duration: float) -> tuple[Region, ...]:
    """BBB_TEXT in the times of a clip starting *at* seconds into the film."""
    return tuple(
        (x, y, w, h, s - at, e - at)
        for x, y, w, h, s, e in BBB_TEXT
        if e > at and s < at + duration
    )


#: the whole film with three texts, as first measured (0.2 samples a second)
BBB_LONG_TEXTS = (
    Text("@meadow_tales", "w-tw-16", "h-th-14", 20, "Inter-Bold.ttf", "white@0.85"),
    Text("SPRING", "(w-tw)/2", "60", 46, "Anton.ttf", "yellow", 60.0, 120.0),
    Text(
        "Recorded on location",
        "(w-tw)/2",
        "h-60",
        22,
        "Lato-Bold.ttf",
        "white",
        200.0,
        320.0,
        box="black@0.55",
    ),
)


def clips(bbb: str | None, quick: bool = False) -> list[Clip]:
    """Every clip of the benchmark: every text set on every background (*quick*:
    no text and one set each, and not the whole film)."""
    out: list[Clip] = []
    sets = list(TEXT_SETS.items())
    for i, (bg, graph) in enumerate(BACKGROUNDS.items()):
        chosen = [sets[0], sets[1 + i % (len(sets) - 1)]] if quick else sets
        for j, (name, texts) in enumerate(chosen):
            # 15 s, 10 s or 20 s: how long things last decides too
            length = 15.0 if quick else (15.0, 10.0, 20.0)[(i + j) % 3]
            out.append(Clip(f"{bg}/{name}", graph, length, texts))
    if not bbb:
        return out
    for j, at in enumerate(BBB_AT):
        src, own = f"file:{bbb}:{at}", _bbb_text(at, 20.0)
        chosen = [sets[0], sets[1 + j % (len(sets) - 1)]] if quick else sets
        for name, texts in chosen:
            out.append(Clip(f"bbb{at:g}/{name}", src, 20.0, texts, "bbb", own))
        if at in BBB_SHOTS and not quick:
            shot = _one_shot(*BBB_SHOTS[at])
            out.append(Clip(f"bbb{at:g}/one-shot", src, 20.0, shot, "bbb", own))
    if not quick:
        own = _bbb_text(0.0, 596.0)
        src = f"file:{bbb}:0"
        out.append(Clip("bbb_full/3texts", src, 596.0, BBB_LONG_TEXTS, "bbb_long", own))
        out.append(Clip("bbb_full/none", src, 596.0, (), "bbb_long", own))
    return out


def smoke_clips() -> list[Clip]:
    """A few short generated clips (tests/test_text_find_bench.py): a zooming
    fractal whose centre stays put without being text, and text that must
    still be found over it, over gravel and over a scrolling automaton."""
    bg = BACKGROUNDS
    return [
        Clip("smoke/mandelbrot", bg["mandelbrot"], 10.0),
        Clip("smoke/mandelbrot+subs", bg["mandelbrot"], 10.0, SUBS),
        Clip("smoke/gravel+caption", bg["gravel"], 10.0, (HANDLE, CAPTION_BOX)),
        Clip("smoke/cellauto+subs", bg["cellauto"], 10.0, SUBS),
    ]


# ── making clips ────────────────────────────────────────────────────────────


def _run(argv: Sequence[str], timeout: float = 1800) -> bytes:
    res = proc.run(list(argv), timeout=timeout, text=False)
    if not res.ok:
        raise RuntimeError(res.stderr.decode(errors="replace")[-800:])
    return res.stdout


def _key(*parts: object) -> str:
    return hashlib.sha1(repr(parts).encode()).hexdigest()[:12]


def _text_file(out_dir: str, text: Text) -> str:
    path = os.path.join(out_dir, "texts", _key(text.text) + ".txt")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text.text)
    return path


def clip_path(clip: Clip, out_dir: str) -> str:
    return os.path.join(
        out_dir,
        f"{clip.name.replace('/', '__')}-{_key(clip.source, clip.duration, clip.texts)}.mp4",
    )


def render_cmd(clip: Clip, out_dir: str) -> list[str]:
    """FFmpeg making the clip as ``clip_path(...) + ".part.mp4"``."""
    draw = ",".join(t.filters(_text_file(out_dir, t)) for t in clip.texts)
    if clip.source.startswith("file:"):
        cut = clip.source.rindex(":")
        src, at = clip.source[5:cut], clip.source[cut + 1 :]
        inp = ["-ss", at, "-t", f"{clip.duration:g}", "-i", src]
        graph = f"[0:v]scale={W}:{H},setsar=1,format=yuv420p"
    else:
        inp = ["-f", "lavfi", "-t", f"{clip.duration:g}", "-i", clip.source]
        graph = "[0:v]format=yuv420p"
    if draw:
        graph += "," + draw
    graph += ",format=yuv420p[v]"
    return [
        ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", *inp,
        "-filter_complex", graph, "-map", "[v]", "-an", "-threads", "2",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        clip_path(clip, out_dir) + ".part.mp4",
    ]  # fmt: skip


def render_all(todo: Sequence[Clip], out_dir: str, jobs: int) -> None:
    """Make every clip not made yet, *jobs* at a time."""
    waiting = [c for c in todo if not os.path.exists(clip_path(c, out_dir))]
    running: list[tuple[Clip, Any]] = []  # (clip, its FFmpeg)
    while waiting or running:
        while waiting and len(running) < jobs:
            clip = waiting.pop(0)
            running.append((clip, proc.spawn(render_cmd(clip, out_dir), stderr=proc.PIPE)))
        clip, child = running.pop(0)
        _, err = child.communicate()
        proc.forget(child)
        if child.returncode:
            raise RuntimeError(f"{clip.name}: {err.decode(errors='replace')[-800:]}")
        os.replace(clip_path(clip, out_dir) + ".part.mp4", clip_path(clip, out_dir))


def render(clip: Clip, out_dir: str) -> str:
    """The clip as an H.264 file in *out_dir* (made once)."""
    render_all([clip], out_dir, 1)
    return clip_path(clip, out_dir)


def truth(text: Text, out_dir: str) -> tuple[int, int, int, int]:
    """Where *text* is drawn (x, y, w, h pixels): drawn alone on black, fully opaque."""
    solid = Text(
        text.text,
        text.x,
        text.y,
        text.size,
        text.font,
        "white",
        border=text.border,
        border_color="white",
        box="white" if text.box else "",
        shadow=0,
        bar=":".join([*text.bar.split(":")[:4], "white"]) if text.bar else "",
    )
    raw = _run([
        ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=black:s={W}x{H}:d=0.04",
        "-vf", solid.filters(_text_file(out_dir, text), timed=False) + ",format=gray",
        "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ])  # fmt: skip
    xs = [i % W for i, v in enumerate(raw) if v > 40]
    ys = [i // W for i, v in enumerate(raw) if v > 40]
    if not xs:
        raise RuntimeError(f"nothing drawn for {text.text!r}")
    return min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1


# ── scoring ─────────────────────────────────────────────────────────────────


@dataclass
class Score:
    texts: int = 0
    found_sure: int = 0
    found_any: int = 0
    false_sure: int = 0
    false_any: int = 0
    finds: int = 0
    ignored: int = 0  # on the picture's own text
    missed: list[str] = field(default_factory=list)
    false_boxes: list[str] = field(default_factory=list)

    def add(self, other: Score) -> None:
        for name in (
            "texts",
            "found_sure",
            "found_any",
            "false_sure",
            "false_any",
            "finds",
            "ignored",
        ):
            setattr(self, name, getattr(self, name) + getattr(other, name))
        self.missed += other.missed
        self.false_boxes += other.false_boxes


def _inter(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix = max(0.0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    return ix * iy


def _box(f: tf.Found) -> tuple[float, float, float, float]:
    return f.x * W, f.y * H, f.w * W, f.h * H


def _when(start: float, end: float | None, duration: float) -> tuple[float, float]:
    return start, duration if end is None else end


def _touches(
    f: tf.Found, gt: tuple[int, int, int, int], when: tuple[float, float], dur: float
) -> bool:
    """*f* is (part of) this text: overlapping a good part of either box, at its time."""
    fb = _box(f)
    inter = _inter(fb, gt)
    if inter < 0.25 * min(fb[2] * fb[3], gt[2] * gt[3]):
        return False
    fs, fe = _when(f.start, f.end, dur)
    return min(fe, when[1] + 1.0) - max(fs, when[0] - 1.0) > 0


def _own(f: tf.Found, region: Region, dur: float) -> bool:
    """*f* is mostly on the picture's own text (see Clip.ignore)."""
    x, y, w, h, start, end = region
    fb = _box(f)
    fs, fe = _when(f.start, f.end, dur)
    return _inter(fb, (x, y, w, h)) >= 0.5 * fb[2] * fb[3] and min(fe, end) - max(fs, start) > 0


def _covered(
    finds: list[tf.Found], gt: tuple[int, int, int, int], when: tuple[float, float], dur: float
) -> bool:
    """The text is found: finds touching it cover at least half its box for at
    least half its time."""
    hits = [f for f in finds if _touches(f, gt, when, dur)]
    area = sum(_inter(_box(f), gt) for f in hits)
    if area < 0.5 * gt[2] * gt[3]:
        return False
    span = when[1] - when[0]
    covered = 0.0
    for f in hits:
        fs, fe = _when(f.start, f.end, dur)
        covered = max(covered, min(fe, when[1]) - max(fs, when[0]))
    return covered >= 0.5 * span


def score(clip: Clip, found: list[tf.Found], out_dir: str) -> Score:
    s = Score(texts=len(clip.texts), finds=len(found))
    truths = [(truth(t, out_dir), _when(t.start, t.end, clip.duration)) for t in clip.texts]
    sure = [f for f in found if f.sure]
    for t, (gt, when) in zip(clip.texts, truths, strict=True):
        if _covered(sure, gt, when, clip.duration):
            s.found_sure += 1
        else:
            s.missed.append(
                f"{clip.name}: {t.text!r}{'' if _covered(found, gt, when, clip.duration) else ' (not even unsure)'}"
            )
        if _covered(found, gt, when, clip.duration):
            s.found_any += 1
    for f in found:
        if any(_touches(f, gt, when, clip.duration) for gt, when in truths):
            continue
        if any(_own(f, region, clip.duration) for region in clip.ignore):
            s.ignored += 1
            continue
        s.false_any += 1
        s.false_sure += f.sure
        if f.sure:
            x, y, w, h = (round(v) for v in _box(f))
            s.false_boxes.append(
                f"{clip.name}: {w}x{h} at {x},{y} {f.start:.1f}-{'end' if f.end is None else f'{f.end:.1f}'}"
                f"{'' if f.textlike else ' (logo)'}"
            )
    return s


def grids(clip: Clip, out_dir: str) -> list[tf.Grid]:
    """The clip's samples (cached: they change only when sampling does)."""
    path = render(clip, out_dir)
    cache = f"{path}.{_key(tf.sample_cmd('', W, H, clip.duration))}.grids"
    if os.path.exists(cache):
        with open(cache, "rb") as fh:
            return pickle.load(fh)
    out = tf.sample(path, W, H, clip.duration)
    with open(cache + ".part", "wb") as fh:
        pickle.dump(out, fh)
    os.replace(cache + ".part", cache)
    return out


def measure(clip: Clip, out_dir: str, finder: Any = tf) -> Score:
    """*clip* scored with *finder* (core.ops.text_find, or another version of it)."""
    found = finder.find(grids(clip, out_dir), W, H, clip.duration)
    return score(clip, found, out_dir)


def load_finder(path: str) -> Any:
    """Another version of text_find.py (e.g. ``git show HEAD~1:core/ops/text_find.py``)
    to compare with: its find() is used on the same samples."""
    spec = importlib.util.spec_from_file_location("text_find_before", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # its dataclasses look themselves up there
    spec.loader.exec_module(module)
    return module


def _line(name: str, s: Score) -> str:
    return (
        f"{name:34} texts {s.texts:3}  sure {s.found_sure:3}  any {s.found_any:3}"
        f"  | false sure {s.false_sure:3}  false any {s.false_any:3}"
    )


def _totals(kind: str, s: Score) -> str:
    return (
        f"{kind:10} recall sure {s.found_sure}/{s.texts}  any {s.found_any}/{s.texts}"
        f"  | false sure {s.false_sure}  false any {s.false_any}"
        f"  ({s.finds} finds, {s.ignored} on the film's own text)"
    )


def _args(argv: Sequence[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--bbb", help="Big Buck Bunny (any size) for real scenery")
    ap.add_argument(
        "--out", default=os.path.join(os.environ.get("TMPDIR", "/tmp"), "text_find_bench")
    )
    ap.add_argument("--only", default="", help="only clips whose name contains this")
    ap.add_argument("--quick", action="store_true", help="fewer clips")
    ap.add_argument("--smoke", action="store_true", help="only the tests' few clips")
    ap.add_argument("--before", help="another text_find.py to compare with")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--json", help="write the per-clip numbers here")
    ap.add_argument("-v", action="store_true", help="list every miss and false sure find")
    return ap.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _args(argv)
    os.makedirs(args.out, exist_ok=True)
    todo = smoke_clips() if args.smoke else clips(args.bbb, args.quick)
    todo = [c for c in todo if args.only in c.name]
    render_all(todo, args.out, args.jobs)
    finders = {"after": tf}
    if args.before:
        finders = {"before": load_finder(args.before), **finders}
    rows = []
    totals: dict[str, dict[str, Score]] = {name: {} for name in finders}
    t0 = time.monotonic()
    for clip in todo:
        for name, finder in finders.items():
            s = measure(clip, args.out, finder)
            for kind in (clip.kind, "ALL"):
                totals[name].setdefault(kind, Score()).add(s)
            numbers = {k: v for k, v in vars(s).items() if isinstance(v, int)}
            rows.append({"clip": clip.name, "finder": name, **numbers})
            label = f"{clip.name} ({name})" if args.before else clip.name
            print(_line(label, s), flush=True)
    for name, groups in totals.items():
        print(f"\n{name}:" if args.before else "")
        for kind in sorted(groups, key=lambda kind: kind == "ALL"):
            print(_totals(kind, groups[kind]))
        if args.v:
            print("\nmissed (as sure):", *groups["ALL"].missed, sep="\n  ")
            print("\nfalse sure finds:", *groups["ALL"].false_boxes, sep="\n  ")
    print(f"({time.monotonic() - t0:.0f} s)")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
