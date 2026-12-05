"""Slideshow Maker: its panels.  The slide editor shows and stores the slide
chosen in the list; the slideshow's settings give its look, timing and
captions; the music box keeps the tracks and gives the music."""

from __future__ import annotations

import contextlib
import os
import random
import tkinter as tk
from collections.abc import Callable, Iterable
from functools import partial
from tkinter import ttk
from typing import TypeVar

from core import ass, tasks
from core import ffmpeg as ff
from core.i18n import t, t_or
from core.ops import slideshow as ss
from core.ops import transitions as tr
from core.scaling import px
from tabs import common
from tabs.base_tab import add_tooltip, form_row
from tabs.kit.time_fields import MomentPicker, RangePicker
from tabs.kit.tktyped import on_write, selected_rows
from tabs.kit.widgets import ColourButton
from tabs.social.slideshow.shared import (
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
from tabs.widgets import pick_other

V = TypeVar("V", bound=tk.Variable)


def combo(parent: tk.Misc, var: tk.StringVar, values: Iterable[str], width: int) -> ttk.Combobox:
    return ttk.Combobox(
        parent, textvariable=var, values=list(values), state="readonly", width=width
    )


class SlideEditor:
    """The "Selected slide" box: its caption, time, transition and - for the kinds
    that have them - motion, the part of a video, or a card's words and colour."""

    def __init__(
        self,
        body: tk.Misc,
        *,
        edited: Callable[[], object],
        preview: Callable[[], object],
    ) -> None:
        self._edited = edited
        self.loading = False  # filling it in: its traces must not write back
        self.box = tk.LabelFrame(body, text=t("slideshow.selected_slide"), padx=px(10), pady=px(6))
        self.box.pack(fill="x", padx=px(20), pady=px(4))
        row = tk.Frame(self.box)
        row.pack(fill="x")
        tk.Label(row, text=t("slideshow.caption"), width=12, anchor="w").pack(side="left")
        self.caption = self._traced(tk.StringVar())
        tk.Entry(row, textvariable=self.caption, width=40).pack(side="left", fill="x", expand=True)
        row = tk.Frame(self.box)
        row.pack(fill="x", pady=px(3, 0))
        tk.Label(row, text=t("slideshow.time_s"), width=12, anchor="w").pack(side="left")
        self.seconds = self._traced(tk.StringVar())
        secs = tk.Entry(row, textvariable=self.seconds, width=6)
        secs.pack(side="left")
        add_tooltip(secs, t("slideshow.empty_as_the_slideshow_videos_the_length"))
        tk.Label(row, text=t("slideshow.transition_after")).pack(side="left", padx=px(12, 4))
        self.transition = self._traced(tk.StringVar(value=same()))
        ttk.Combobox(
            row,
            textvariable=self.transition,
            values=[same(), *TRANSITIONS.values()],
            state="readonly",
            width=34,
        ).pack(side="left")
        tk.Button(row, text=t("youtube.preview"), relief="flat", command=preview).pack(
            side="left", padx=px(6, 0)
        )
        self._build_kind_rows()

    def _traced(self, var: V) -> V:
        on_write(var, self._edited)
        return var

    def _build_kind_rows(self) -> None:
        """The rows that only some kinds of slide have (shown for those)."""
        self.motion_row = tk.Frame(self.box)
        tk.Label(self.motion_row, text=t("slideshow.motion"), width=12, anchor="w").pack(
            side="left"
        )
        self.motion = self._traced(tk.StringVar(value=same()))
        ttk.Combobox(
            self.motion_row,
            textvariable=self.motion,
            values=[same(), *MOTIONS.values()],
            state="readonly",
            width=26,
        ).pack(side="left")
        self.video_row = tk.Frame(self.box)
        tk.Label(self.video_row, text=t("slideshow.part"), width=12, anchor="w").pack(side="left")
        self.part = RangePicker(
            self.video_row,
            start="0",
            end_hint=t_or("hint.empty_to_the_end", "(empty = to the end)"),
            on_change=self._edited,
        )
        self.part.pack(side="left")
        self.sound = self._traced(tk.BooleanVar(value=True))
        tk.Checkbutton(
            self.video_row, text=t("slideshow.keep_its_sound"), variable=self.sound
        ).pack(side="left", padx=px(12, 0))
        self.card_row = tk.Frame(self.box)
        tk.Label(self.card_row, text=t("chapter_markers.title"), width=12, anchor="w").pack(
            side="left"
        )
        self.card_title = self._traced(tk.StringVar())
        tk.Entry(self.card_row, textvariable=self.card_title, width=26).pack(side="left")
        tk.Label(self.card_row, text=t("slideshow.subtitle_2")).pack(side="left", padx=px(10, 4))
        self.card_subtitle = self._traced(tk.StringVar())
        tk.Entry(self.card_row, textvariable=self.card_subtitle, width=26).pack(side="left")
        self.card_colour = ColourButton(
            self.card_row,
            "#101010",
            text=t("intro_maker.background_section"),
            width=10,
            on_change=lambda _c: self._edited(),
        )
        self.card_colour.pack(side="left", padx=px(10, 0))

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
        for row, kinds in (
            (self.motion_row, (ss.Kind.PHOTO,)),
            (self.video_row, (ss.Kind.VIDEO,)),
            (self.card_row, (ss.Kind.CARD,)),
        ):
            if slide is not None and slide.kind in kinds:
                row.pack(fill="x", pady=px(3, 0))
            else:
                row.pack_forget()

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


class ShowSettings:
    """The "Slideshow" box: each slide's time and the transitions', the
    transition and motion, framing, size and frame rate, and captions."""

    def __init__(self, body: tk.Misc) -> None:
        opt = tk.LabelFrame(body, text=t("slideshow.slideshow"), padx=px(10), pady=px(6))
        opt.pack(fill="x", padx=px(20), pady=px(6))
        self.seconds, self.trans_seconds = tk.StringVar(value="4"), tk.StringVar(value="1.0")
        form_row(
            opt,
            0,
            t("slideshow.seconds_per_slide"),
            tk.Entry(opt, textvariable=self.seconds, width=6),
            tk.Label(opt, text=t("slideshow.transition_s")),
            tk.Entry(opt, textvariable=self.trans_seconds, width=6),
            label_width=16,
            pady=2,
        )
        self.transition = tk.StringVar(value=TRANSITIONS["fade"])
        self.motion = tk.StringVar(value=MOTIONS[RANDOM])
        form_row(
            opt,
            1,
            t("slideshow.transition"),
            combo(opt, self.transition, TRANSITIONS.values(), 34),
            tk.Label(opt, text=t("slideshow.motion")),
            combo(opt, self.motion, MOTIONS.values(), 24),
            label_width=16,
            pady=2,
        )
        self._build_framing(opt)
        self.size, self.fps = tk.StringVar(value=next(iter(RESOLUTIONS))), tk.StringVar(value="30")
        form_row(
            opt,
            3,
            t("hard_subber.size_label"),
            combo(opt, self.size, RESOLUTIONS, 30),
            tk.Label(opt, text="FPS:"),
            combo(opt, self.fps, ("24", "25", "30", "50", "60"), 5),
            label_width=16,
            pady=2,
        )
        self.captions, self.caption_font = (
            tk.BooleanVar(value=True),
            tk.StringVar(value="Montserrat"),
        )
        self.caption_place = tk.StringVar(value=CAPTION_POS["bottom"])
        form_row(
            opt,
            4,
            t("slideshow.captions"),
            tk.Checkbutton(opt, text=t("slideshow.show"), variable=self.captions),
            combo(opt, self.caption_font, ass.families(), 14),
            combo(opt, self.caption_place, CAPTION_POS.values(), 16),
            label_width=16,
            pady=2,
        )
        self.fade_ends = tk.BooleanVar(value=False)
        form_row(
            opt,
            5,
            t("slideshow.start_and_end"),
            tk.Checkbutton(opt, text=t("slideshow.fade_in_and_out"), variable=self.fade_ends),
            label_width=16,
            pady=2,
        )

    def _build_framing(self, opt: tk.Misc) -> None:
        self.fit, self.zoom = tk.StringVar(value=FITS["blur"]), tk.DoubleVar(value=1.2)
        zoom = tk.Scale(
            opt,
            variable=self.zoom,
            from_=1.05,
            to=1.6,
            resolution=0.05,
            orient="horizontal",
            length=px(120),
        )
        form_row(
            opt,
            2,
            t("slideshow.framing"),
            combo(opt, self.fit, FITS.values(), 28),
            tk.Label(opt, text=t("slideshow.motion_amount")),
            zoom,
            label_width=16,
            pady=2,
        )
        self.bars = ColourButton(opt, "#000000", text=t("slideshow.bars_colour"), width=10)
        self.bars.grid(row=2, column=5, sticky="w")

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


class MusicBox:
    """The "Music" box: tracks one after another, where the first starts, the
    volume and fades, and how the slides go with it."""

    def __init__(self, body: tk.Misc, pick: Callable[[str], list[str]]) -> None:
        self._pick = pick  # a file dialog for sound files
        self.tracks: list[tuple[str, float]] = []  # (file, length)
        box = tk.LabelFrame(body, text=t("slideshow.music_optional"), padx=px(10), pady=px(6))
        box.pack(fill="x", padx=px(20), pady=px(4))
        top = tk.Frame(box)
        top.pack(fill="x")
        self._list = tk.Listbox(top, height=3, activestyle="none")
        self._list.pack(side="left", fill="x", expand=True)
        btns = tk.Frame(top)
        btns.pack(side="left", padx=px(6, 0))
        for text, cmd in (
            (t_or("slideshow.add_music", "➕ Add music"), self.add),
            ("⬆", partial(self.move, -1)),
            ("⬇", partial(self.move, 1)),
            ("🗑", self.remove),
        ):
            tk.Button(btns, text=text, relief="flat", command=cmd).pack(side="left", padx=px(1))
        self._build_level(box)
        self._build_fit(box)

    def _build_level(self, box: tk.Misc) -> None:
        row = tk.Frame(box)
        row.pack(fill="x", pady=px(4, 0))
        tk.Label(row, text=t("slideshow.start_the_first_track_at")).pack(side="left")
        self.start = MomentPicker(row, value="0", width=8)
        self.start.pack(side="left", padx=px(4, 12))
        self.volume = tk.DoubleVar(value=0.9)
        tk.Label(row, text=t("slideshow.volume_label")).pack(side="left")
        tk.Scale(
            row,
            variable=self.volume,
            from_=0.1,
            to=1.5,
            resolution=0.05,
            orient="horizontal",
            length=px(120),
        ).pack(side="left")
        self.fade_in, self.fade_out = tk.StringVar(value="0.5"), tk.StringVar(value="3")
        for label, var in (
            (t_or("slideshow.fade_in_s", "Fade in (s):"), self.fade_in),
            (t_or("slideshow.fade_out_s", "Fade out (s):"), self.fade_out),
        ):
            tk.Label(row, text=label).pack(side="left", padx=px(10, 2))
            tk.Entry(row, textvariable=var, width=4).pack(side="left")

    def _build_fit(self, box: tk.Misc) -> None:
        row = tk.Frame(box)
        row.pack(fill="x", pady=px(2, 0))
        self.duck, self.fit, self.on_beat = (
            tk.BooleanVar(value=True),
            tk.BooleanVar(value=False),
            tk.BooleanVar(value=False),
        )
        for text, var, tip in (
            (
                t_or(
                    "slideshow.quieter_while_a_video_clip_speaks",
                    "Quieter while a video clip speaks",
                ),
                self.duck,
                "The music dips under the clips' own sound",
            ),
            (
                t_or("slideshow.fit_the_slideshow_to_the_music", "Fit the slideshow to the music"),
                self.fit,
                "Photos, GIFs and cards share the music's length (slides with their own time keep it)",
            ),
            (
                t_or("slideshow.change_slides_on_the_beat", "Change slides on the beat"),
                self.on_beat,
                "Every cut or transition starts on the nearest beat of the first track",
            ),
        ):
            cb = tk.Checkbutton(row, text=text, variable=var)
            cb.pack(side="left", padx=px(0, 12))
            add_tooltip(cb, tip)

    def add(self) -> None:
        for path in self._pick("audio"):
            tasks.submit(
                partial(probe, path), on_done=partial(self._probed, path), name="SlideshowMusic"
            )

    def _probed(self, path: str, facts: tuple[float, bool]) -> None:
        length, _audio = facts
        if length > 0:
            self.tracks.append((path, length))
            self._refresh(len(self.tracks) - 1)

    def _refresh(self, select: int | None = None) -> None:
        self._list.delete(0, tk.END)
        for path, length in self.tracks:
            self._list.insert(
                tk.END, f"{os.path.basename(path)}   ({ff.format_time(length, ms=False)})"
            )
        if select is not None and 0 <= select < len(self.tracks):
            self._list.selection_set(select)

    def move(self, delta: int) -> None:
        sel = selected_rows(self._list)
        if sel and 0 <= sel[0] + delta < len(self.tracks):
            i = sel[0]
            self.tracks[i], self.tracks[i + delta] = self.tracks[i + delta], self.tracks[i]
            self._refresh(i + delta)

    def remove(self) -> None:
        sel = selected_rows(self._list)
        if sel:
            del self.tracks[sel[0]]
            self._refresh()

    def set(self, paths_and_lengths: list[tuple[str, float]]) -> None:
        self.tracks = list(paths_and_lengths)
        self._refresh()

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
