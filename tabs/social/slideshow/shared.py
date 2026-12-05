"""Slideshow Maker: what its parts share - the choices' names, a slide as set on the
page, small helpers, and the job that renders the slideshow in the background."""

from __future__ import annotations

import os
import random
import re
import shutil
from dataclasses import dataclass, replace

from core import beats as beats_core
from core import ffmpeg as ff
from core import proc
from core.i18n import Choices, Labels, t, t_or
from core.ops import slideshow as ss
from core.ops import transitions as tr
from core.paths import temp_dir
from core.queue_manager import TaskContext

RANDOM = "random"


def same() -> str:
    """A slide's choice that follows the slideshow's."""
    return t_or("slideshow.as_the_slideshow", "(as the slideshow)")


MOTIONS = Labels(
    "slideshow.motions",
    {
        "zoom_in": "Zoom in",
        "zoom_out": "Zoom out",
        "pan_right": "Pan right",
        "pan_left": "Pan left",
        "pan_up": "Pan up",
        "pan_down": "Pan down",
        RANDOM: "Random (varies per slide)",
        "static": "None (still)",
    },
)
FITS = Labels(
    "slideshow.fits",
    {
        "fill": "Fill the frame (crop edges)",
        "blur": "Fit with blurred background",
        "bars": "Fit with plain bars",
    },
)
RESOLUTIONS = Choices(
    "slideshow.resolutions",
    {
        "1920×1080 (YouTube)": (1920, 1080),
        "3840×2160 (4K)": (3840, 2160),
        "1280×720 (HD)": (1280, 720),
        "1080×1920 (Reels / Shorts)": (1080, 1920),
        "1080×1350 (Instagram portrait)": (1080, 1350),
        "1080×1080 (square)": (1080, 1080),
    },
)
CAPTION_POS = Labels(
    "slideshow.caption_pos", {"bottom": "Bottom", "top": "Top", "lower_third": "Lower third (left)"}
)
KIND_NAMES = Labels(
    "slideshow.kind_names",
    {
        ss.Kind.PHOTO: "Photo",
        ss.Kind.ANIMATION: "GIF",
        ss.Kind.VIDEO: "Video",
        ss.Kind.CARD: "Card",
    },
)
#: the transitions the drop-downs offer, by name, as they're shown
TRANSITIONS = Labels(
    "slideshow.transitions",
    {
        RANDOM: "Random (an everyday one per slide)",
        ss.CUT: "None (cut)",
        **{
            name: f"{group}: {label}"
            for group, names in tr.GROUPS.items()
            for name, label in names.items()
        },
    },
)


@dataclass
class Slide:
    """A slide as set on the page (None: as the slideshow)."""

    path: str
    kind: ss.Kind
    caption: str = ""
    seconds: float | None = None
    transition: str | None = None  # into the next slide
    motion: str | None = None
    start: float = 0.0  # videos: the part shown
    end: float | None = None
    sound: bool = True  # videos: keep their sound
    length: float | None = None  # videos and GIFs: the file's length (None: not read yet)
    has_audio: bool = False
    card: ss.Card | None = None

    @property
    def name(self) -> str:
        if self.card is not None:
            return self.card.title or "(card)"
        return os.path.basename(self.path)


def natural_key(path: str) -> list[int | str]:
    return [
        int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", os.path.basename(path))
    ]


def probe(path: str) -> tuple[float, bool]:
    info = ff.try_probe(path)
    return (info.duration, info.has_audio) if info else (0.0, False)


def name_key(s: Slide) -> list[int | str]:
    return natural_key(s.path or s.name)


def date_key(s: Slide) -> float:
    try:
        return os.path.getmtime(s.path)
    except OSError:
        return 0.0


def is_number(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True


def pick_motion(name: str, moves: list[str], rng: random.Random) -> str:
    return rng.choice(moves) if name == RANDOM else name


def make_preview(pair: list[ss.Slide], join: ss.Join, look: ss.Look) -> str:
    """Two slides and their join as a small video (worker thread); its path."""
    folder = temp_dir("slideshow_preview_")
    clips: list[str] = []
    for k, slide in enumerate(pair):
        clip = ss.clip_name(folder, k, slide)
        card = (
            ss.card_script(slide.card, look).write(os.path.join(folder, f"c{k}.ass"))
            if slide.card
            else ""
        )
        res = proc.run(ss.slide_cmd(slide, look, clip, card), timeout=300)
        if not res.ok:
            shutil.rmtree(folder, ignore_errors=True)
            raise RuntimeError(res.last_error_line() or "a slide couldn't be made")
        clips.append(clip)
    out = os.path.join(folder, "preview.mp4")
    res = proc.run(ss.join_cmd(clips, pair, [join], out, enc=ss.PREVIEW_ENCODE), timeout=300)
    if not res.ok:
        raise RuntimeError(res.last_error_line() or "the preview couldn't be made")
    return out


@dataclass(frozen=True, kw_only=True)
class SlideshowJob:
    """Every slide into a clip, then one pass joining them (transitions,
    captions, sound); with *on_beat*, the changes first move onto the beats."""

    slides: list[ss.Slide]
    joins: list[ss.Join]
    look: ss.Look
    music: ss.Music | None
    on_beat: bool
    caption_style: tuple[str, str]
    encode: ss.Encode
    ends: float = 0.0  # fade in from black and out at the end over this many seconds

    def _beat_slides(self, ctx: TaskContext) -> list[ss.Slide]:
        if not (self.on_beat and self.music):
            return self.slides
        ctx.log(t("slideshow.finding_the_beats_in_the_music"))
        found, bpm = beats_core.find_beats(self.music.tracks[0])
        ctx.log(t("slideshow.bpm_0f_bpm", bpm=bpm))
        offset = self.music.offset
        times = [b - offset for b in found if b >= offset]
        seconds = ss.on_beats([s.seconds for s in self.slides], self.joins, times)
        return [replace(s, seconds=n) for s, n in zip(self.slides, seconds, strict=True)]

    def run(self, _p: object, _c: object, ctx: TaskContext) -> int:
        tmp = ctx.tempdir()
        slides = self._beat_slides(ctx)
        n = len(slides)
        clips: list[str] = []
        for i, slide in enumerate(slides):
            ctx.log(
                t(
                    "slideshow.slide_i_n_value",
                    i=i + 1,
                    n=n,
                    value=os.path.basename(slide.path) or "card",
                )
            )
            clip = ss.clip_name(tmp, i, slide)
            card = (
                ss.card_script(slide.card, self.look).write(os.path.join(tmp, f"c{i}.ass"))
                if slide.card
                else ""
            )
            ctx.span(0.7 * i / n, 0.7 * (i + 1) / n).run(
                ss.slide_cmd(slide, self.look, clip, card), duration=slide.seconds
            )
            clips.append(clip)
        captions = ""
        if any(s.caption.strip() for s in slides):
            script = ss.caption_script(slides, self.joins, self.look, self.caption_style)
            captions = script.write(os.path.join(tmp, "captions.ass"))
        total = ss.timeline([s.seconds for s in slides], self.joins)[1]
        cmd = ss.join_cmd(
            clips,
            slides,
            self.joins,
            ctx.output(),
            enc=self.encode,
            music=self.music,
            captions_ass=captions,
            ends=self.ends,
        )
        ctx.span(0.7, 1.0).run(cmd, duration=total)
        return 0
