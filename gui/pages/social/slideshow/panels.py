"""Slideshow Maker: its boxes.  The slide editor shows and stores the slide chosen
in the list; the slideshow's settings give its look, timing and captions; the
music box keeps the tracks and gives the music.  QML reads each as
``page.parts.<box>``, its Vars in ``.vars``."""

from __future__ import annotations

import contextlib
import os
import random
from collections.abc import Callable
from functools import partial
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ass, tasks
from core import ffmpeg as ff
from core.i18n import t
from core.ops import slideshow as ss
from core.ops import transitions as tr
from gui.kit import common, dialogs
from gui.kit.time_fields import Moment, Span
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.kit.widgets import ColourBox, pick_other
from gui.pages.social.slideshow.shared import (
    CAPTION_POS,
    FITS,
    MOTIONS,
    RANDOM,
    RESOLUTIONS,
    TRANSITIONS,
    Slide,
    is_number,
    probe,
    same,
)


class SlideEditor(QObject):
    """The "Selected slide" box: its caption, time, transition and - for the kinds
    that have them - motion, the part of a video, or a card's words and colour."""

    page_part = True
    shown = Signal()

    def __init__(self, *, edited: Callable[[], object]) -> None:
        super().__init__()
        self._edited = edited
        self.loading = False  # filling it in: its traces must not write back
        self._kind = ""
        self.caption = self._traced(StringVar())
        self.seconds = self._traced(StringVar())
        self.transition = self._traced(StringVar(same()))
        self.motion = self._traced(StringVar(same()))
        self.part = Span(
            start="0",
            end_hint=t("hint.empty_to_the_end"),
            on_change=self._edit,
        )
        self.sound = self._traced(BooleanVar(True))
        self.card_title = self._traced(StringVar())
        self.card_subtitle = self._traced(StringVar())
        self.card_colour = ColourBox("#101010", on_change=lambda _c: self._edit())

    def _traced(self, var: Any) -> Any:
        var.trace_add("write", lambda *_: self._edit())
        return var

    def _edit(self) -> None:
        if not self.loading:
            self._edited()

    def show(self, slide: Slide | None) -> None:
        """Fill the box with *slide* (None: empty), showing the rows its kind has."""
        self.loading = True
        try:
            self.caption.set(slide.caption if slide else "")
            self.seconds.set(f"{slide.seconds:g}" if slide and slide.seconds is not None else "")
            self.transition.set(
                TRANSITIONS.get(slide.transition or "", same()) if slide else same()
            )
            self.motion.set(MOTIONS.get(slide.motion or "", same()) if slide else same())
            self.part.set(slide.start if slide else 0.0, slide.end if slide else None)
            self.sound.set(slide.sound if slide else True)
            card = slide.card if slide else None
            self.card_title.set(card.title if card else "")
            self.card_subtitle.set(card.subtitle if card else "")
            self.card_colour.set(card.background if card else "#101010")
        finally:
            self.loading = False
        self._kind = slide.kind.value if slide is not None else ""
        self.shown.emit()

    def store(self, s: Slide) -> None:
        """Into *s*, what the box says (bad numbers wait for the render to explain)."""
        s.caption = self.caption.get()
        text = self.seconds.get().strip()
        s.seconds = float(text) if is_number(text) else None
        s.transition = TRANSITIONS.code_of(self.transition.get()) or None
        s.motion = MOTIONS.code_of(self.motion.get()) or None
        s.sound = self.sound.get()
        with contextlib.suppress(ValueError):  # a bad part is explained when rendering
            s.start, s.end = self.part.span()
        if s.card is not None:
            s.card = ss.Card(
                self.card_title.get(), self.card_subtitle.get(), self.card_colour.colour
            )

    # QML ─────────────────────────────────────────────────────────────────────
    def _g_kind(self) -> str:
        return self._kind

    def _g_vars(self) -> dict[str, QObject]:
        return {
            "caption": self.caption,
            "seconds": self.seconds,
            "transition": self.transition,
            "motion": self.motion,
            "sound": self.sound,
            "cardTitle": self.card_title,
            "cardSubtitle": self.card_subtitle,
        }

    def _g_lists(self) -> dict[str, list[str]]:
        return {
            "transitions": [same(), *TRANSITIONS.values()],
            "motions": [same(), *MOTIONS.values()],
        }

    def _g_part(self) -> QObject:
        return self.part

    def _g_colour(self) -> QObject:
        return self.card_colour

    kind = Property(str, _g_kind, notify=shown)  # type: ignore[assignment]
    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    lists = Property("QVariantMap", _g_lists, constant=True)  # type: ignore[assignment]
    span = Property(QObject, _g_part, constant=True)  # type: ignore[assignment]
    colour = Property(QObject, _g_colour, constant=True)  # type: ignore[assignment]


class ShowSettings(QObject):
    """The "Slideshow" box: each slide's time and the transitions', the transition
    and motion, framing, size and frame rate, and captions."""

    page_part = True

    def __init__(self) -> None:
        super().__init__()
        self.seconds, self.trans_seconds = StringVar("4"), StringVar("1.0")
        self.transition = StringVar(TRANSITIONS["fade"])
        self.motion = StringVar(MOTIONS[RANDOM])
        self.fit, self.zoom = StringVar(FITS["blur"]), DoubleVar(1.2)
        self.bars = ColourBox("#000000")
        self.size, self.fps = StringVar(next(iter(RESOLUTIONS))), StringVar("30")
        self.fade_ends = BooleanVar(False)  # in from black, out at the end
        self.captions, self.caption_font = BooleanVar(True), StringVar("Montserrat")
        self.caption_place = StringVar(CAPTION_POS["bottom"])

    def surprise(self) -> None:
        """A random transition, slide motion, framing and caption font."""
        trans = [v for k, v in TRANSITIONS.items() if k not in (RANDOM, ss.CUT)]
        self.transition.set(pick_other(trans, self.transition.get()))
        self.motion.set(pick_other(list(MOTIONS.values()), self.motion.get()))
        self.fit.set(pick_other(list(FITS.values()), self.fit.get()))
        self.caption_font.set(pick_other(ass.families(), self.caption_font.get()))

    def look(self) -> ss.Look:
        w, h = RESOLUTIONS.get(self.size.get(), (1920, 1080))
        fit = FITS.code_of(self.fit.get(), "blur")
        return ss.Look(w, h, self.fps.get() or "30", fit, float(self.zoom.get()), self.bars.colour)

    def default_seconds(self) -> float:
        """A slide's time unless it has its own (ValueError: not a number of seconds)."""
        return common.number(self.seconds.get(), t("slideshow.seconds_per_slide_2"), 0.5, 600)

    def joins(self, slides: list[Slide], rng: random.Random) -> list[ss.Join]:
        """How each slide passes to the next (ValueError: a bad transition time)."""
        default = TRANSITIONS.code_of(self.transition.get(), "fade")
        secs = common.number(self.trans_seconds.get(), t("slideshow.transition_section"), 0.1, 10)
        joins: list[ss.Join] = []
        for s in slides[:-1]:
            name = s.transition or default
            name = rng.choice(tr.EVERYDAY) if name == RANDOM else name
            joins.append(ss.Join(name, 0.0 if name == ss.CUT else secs))
        return joins

    def ends(self) -> float:
        """How long the show fades in from black and out at the end (0: it doesn't)."""
        return ss.END_FADE if self.fade_ends.get() else 0.0

    def caption_style(self) -> tuple[str, str]:
        return self.caption_font.get(), CAPTION_POS.code_of(self.caption_place.get(), "bottom")

    # QML ─────────────────────────────────────────────────────────────────────
    def _g_vars(self) -> dict[str, QObject]:
        return {
            "seconds": self.seconds,
            "transSeconds": self.trans_seconds,
            "transition": self.transition,
            "motion": self.motion,
            "fit": self.fit,
            "zoom": self.zoom,
            "size": self.size,
            "fps": self.fps,
            "fadeEnds": self.fade_ends,
            "captions": self.captions,
            "font": self.caption_font,
            "place": self.caption_place,
        }

    def _g_lists(self) -> dict[str, list[str]]:
        return {
            "transitions": list(TRANSITIONS.values()),
            "motions": list(MOTIONS.values()),
            "fits": list(FITS.values()),
            "sizes": list(RESOLUTIONS),
            "fps": ["24", "25", "30", "50", "60"],
            "fonts": ass.families(),
            "places": list(CAPTION_POS.values()),
        }

    def _g_bars(self) -> QObject:
        return self.bars

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    lists = Property("QVariantMap", _g_lists, constant=True)  # type: ignore[assignment]
    barsColour = Property(QObject, _g_bars, constant=True)  # type: ignore[assignment]


class MusicBox(QObject):
    """The "Music" box: tracks one after another, where the first starts, the
    volume and fades, and how the slides go with it."""

    page_part = True
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.tracks: list[tuple[str, float]] = []  # (file, length)
        self._chosen = -1
        self.start = Moment("0")
        self.volume = DoubleVar(0.9)
        self.fade_in, self.fade_out = StringVar("0.5"), StringVar("3")
        self.duck, self.fit, self.on_beat = BooleanVar(True), BooleanVar(False), BooleanVar(False)

    @Slot()
    def add(self) -> None:
        for path in dialogs.ask_open_many("audio"):
            tasks.submit(
                partial(probe, path), on_done=partial(self._probed, path), name="SlideshowMusic"
            )

    def _probed(self, path: str, facts: tuple[float, bool]) -> None:
        length, _audio = facts
        if length > 0:
            self.tracks.append((path, length))
            self._chosen = len(self.tracks) - 1
            self.changed.emit()

    @Slot(int)
    def choose(self, row: int) -> None:
        self._chosen = row
        self.changed.emit()

    @Slot(int)
    def move(self, delta: int) -> None:
        i = self._chosen
        if 0 <= i < len(self.tracks) and 0 <= i + delta < len(self.tracks):
            self.tracks[i], self.tracks[i + delta] = self.tracks[i + delta], self.tracks[i]
            self._chosen = i + delta
            self.changed.emit()

    @Slot()
    def remove(self) -> None:
        if 0 <= self._chosen < len(self.tracks):
            del self.tracks[self._chosen]
            self._chosen = -1
            self.changed.emit()

    def set(self, paths_and_lengths: list[tuple[str, float]]) -> None:
        self.tracks = list(paths_and_lengths)
        self._chosen = -1
        self.changed.emit()

    def music(self) -> ss.Music | None:
        """The music as set (None: no tracks; ValueError: a bad time)."""
        if not self.tracks:
            return None
        return ss.Music(
            tracks=tuple(p for p, _l in self.tracks),
            lengths=tuple(length for _p, length in self.tracks),
            offset=self.start.seconds(0.0, t("slideshow.music_start")) or 0.0,
            volume=float(self.volume.get()),
            fade_in=common.number(self.fade_in.get() or "0", t("pip.fade_in"), 0, 30),
            fade_out=common.number(self.fade_out.get() or "0", t("exporter.fade_out_2"), 0, 60),
            duck=self.duck.get(),
        )

    # QML ─────────────────────────────────────────────────────────────────────
    def _g_rows(self) -> list[dict[str, Any]]:
        return [
            {
                "text": f"{os.path.basename(p)}   ({ff.format_time(length, ms=False)})",
                "chosen": i == self._chosen,
            }
            for i, (p, length) in enumerate(self.tracks)
        ]

    def _g_vars(self) -> dict[str, QObject]:
        return {
            "volume": self.volume,
            "fadeIn": self.fade_in,
            "fadeOut": self.fade_out,
            "duck": self.duck,
            "fit": self.fit,
            "onBeat": self.on_beat,
        }

    def _g_start(self) -> QObject:
        return self.start

    rows = Property("QVariantList", _g_rows, notify=changed)  # type: ignore[assignment]
    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    startAt = Property(QObject, _g_start, constant=True)  # type: ignore[assignment]
