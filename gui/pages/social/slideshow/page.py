"""Slideshow Maker: the page - the slide list (with its editor), the slideshow's
settings and music (panels.py), planning and rendering."""

from __future__ import annotations

import os
import random
from dataclasses import replace
from functools import partial
from typing import Any

from PySide6.QtCore import Property, QUrl, Signal, Slot

from core import encoders as enc
from core import ffmpeg as ff
from core import tasks
from core.hardware import launch_preview
from core.i18n import t, t_or
from core.ops import slideshow as ss
from core.ops import transitions as tr
from core.paths import user_videos_dir
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import Page, SaveBox
from gui.pages.social.slideshow.panels import MusicBox, ShowSettings, SlideEditor
from gui.pages.social.slideshow.shared import (
    KIND_NAMES,
    MOTIONS,
    RANDOM,
    TRANSITIONS,
    Slide,
    SlideshowJob,
    date_key,
    make_preview,
    name_key,
    natural_key,
    pick_motion,
    probe,
)


class SlideshowPage(Page):
    """Photos, GIFs, clips and title cards into one video: transitions, captions, music."""

    TOOL = ToolId.SLIDESHOW_MAKER
    accepted_kinds = ("media", "image")
    listChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.slides: list[Slide] = []
        self._chosen: int | None = None
        self._editor = SlideEditor(edited=self._edited)
        self._show = ShowSettings()
        self._music = MusicBox()
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.out_row = SaveBox(suggest=self._suggest)
        self.main_action = self._render
        self._selected()

    @Slot()
    def surprise(self) -> None:
        """Surprise me: a random transition, slide motion, framing and caption font."""
        self._show.surprise()

    # ── The slide list ───────────────────────────────────────────────────────
    def _time_text(self, s: Slide) -> str:
        if s.seconds is not None:
            return f"{s.seconds:g}s"
        if s.kind is ss.Kind.VIDEO:
            return "…" if s.length is None else f"{self._part_length(s):.1f}s"
        return t("slideshow.default_time")

    def _row(self, i: int) -> dict[str, Any]:
        s = self.slides[i]
        last = i == len(self.slides) - 1
        trans = "" if last else TRANSITIONS.get(s.transition or "", t("slideshow.default_time"))
        picture = s.kind in (ss.Kind.PHOTO, ss.Kind.ANIMATION) and s.path
        return {
            "n": i + 1,
            "name": s.name,
            "kind": KIND_NAMES[s.kind],
            "code": s.kind.value,
            "time": self._time_text(s),
            "trans": trans,
            "caption": s.caption,
            "thumb": QUrl.fromLocalFile(s.path).toString() if picture else "",
            "chosen": i == self._chosen,
        }

    def _g_rows(self) -> list[dict[str, Any]]:
        return [self._row(i) for i in range(len(self.slides))]

    def _g_count(self) -> str:
        n = len(self.slides)
        return t("slideshow.n_slide_value", n=n, value="s" if n != 1 else "")

    def _g_chosen(self) -> int:
        return -1 if self._chosen is None else self._chosen

    rows = Property("QVariantList", _g_rows, notify=listChanged)  # type: ignore[assignment]
    countText = Property(str, _g_count, notify=listChanged)  # type: ignore[assignment]
    chosen = Property(int, _g_chosen, notify=listChanged)  # type: ignore[assignment]

    def _refresh_list(self, select: int | None = None) -> None:
        self._chosen = select if select is not None and 0 <= select < len(self.slides) else None
        self.listChanged.emit()
        self._selected()

    def _index(self) -> int | None:
        return self._chosen

    @Slot(int)
    def choose(self, i: int) -> None:
        self._refresh_list(i)

    def add_paths(self, paths: list[str]) -> int:
        new = [
            Slide(p, kind)
            for p in paths
            if os.path.isfile(p) and (kind := ss.kind_of(p)) is not None
        ]
        self.slides += new
        for s in new:
            if s.kind in (ss.Kind.VIDEO, ss.Kind.ANIMATION):
                tasks.submit(
                    partial(probe, s.path), on_done=partial(self._probed, s), name="SlideshowProbe"
                )
        self._refresh_list(len(self.slides) - 1 if new else None)
        return len(new)

    def _probed(self, slide: Slide, facts: tuple[float, bool]) -> None:
        slide.length, slide.has_audio = facts
        slide.sound = slide.sound and slide.has_audio
        self.listChanged.emit()

    def load_file(self, path: str) -> bool:
        return self.add_paths([path]) > 0

    @Slot()
    def add_files(self) -> None:
        self.add_paths(self.pick_sources("media"))

    @Slot("QVariantList")
    def drop(self, urls: list[Any]) -> None:
        paths = [u.toLocalFile() if hasattr(u, "toLocalFile") else str(u) for u in urls]
        self.add_paths(sorted(paths, key=natural_key))

    @Slot()
    def add_folder(self) -> None:
        d = dialogs.ask_directory()
        if d:
            files = sorted((os.path.join(d, f) for f in os.listdir(d)), key=natural_key)
            if not self.add_paths(files):
                dialogs.showinfo(
                    t("common.warning"), t("slideshow.no_photos_gifs_or_videos_found_in")
                )

    @Slot()
    def add_card(self) -> None:
        i = self._index()
        at = 0 if i is None else i + 1
        self.slides.insert(
            at, Slide("", ss.Kind.CARD, card=ss.Card(t_or("slideshow.title", "Title"), ""))
        )
        self._refresh_list(at)

    @Slot(int)
    def move(self, delta: int) -> None:
        i = self._index()
        if i is None or not 0 <= i + delta < len(self.slides):
            return
        self.slides[i], self.slides[i + delta] = self.slides[i + delta], self.slides[i]
        self._refresh_list(i + delta)

    @Slot(int, int)
    def move_to(self, i: int, j: int) -> None:
        """Slide *i* dragged to place *j* in the list."""
        if 0 <= i < len(self.slides) and 0 <= j < len(self.slides) and i != j:
            self.slides.insert(j, self.slides.pop(i))
            self._refresh_list(j)

    @Slot()
    def remove(self) -> None:
        i = self._index()
        if i is not None:
            del self.slides[i]
            self._refresh_list(min(i, len(self.slides) - 1))

    @Slot()
    def clear(self) -> None:
        self.slides.clear()
        self._refresh_list()

    @Slot()
    def sort_name(self) -> None:
        self.slides.sort(key=name_key)
        self._refresh_list()

    @Slot()
    def sort_date(self) -> None:
        self.slides.sort(key=date_key)
        self._refresh_list()

    @Slot()
    def shuffle(self) -> None:
        random.shuffle(self.slides)
        self._refresh_list()

    def _selected(self) -> None:
        i = self._index()
        self._editor.show(self.slides[i] if i is not None else None)

    def _edited(self) -> None:
        """A field of the selected slide changed: store it."""
        i = self._index()
        if self._editor.loading or i is None:
            return
        self._editor.store(self.slides[i])
        self.listChanged.emit()

    def set_music(self, paths_and_lengths: list[tuple[str, float]]) -> None:
        """Use these (file, length) tracks (tests, and drops onto the page)."""
        self._music.set(paths_and_lengths)

    # ── Planning ─────────────────────────────────────────────────────────────
    def _suggest(self) -> str:
        first = next((s.path for s in self.slides if s.path), "")
        if first:
            return os.path.join(os.path.dirname(first), "slideshow.mp4")
        return os.path.join(user_videos_dir(), "slideshow.mp4")

    def _part_length(self, s: Slide) -> float:
        end = s.end if s.end is not None else (s.length or 0.0)
        return max(0.1, min(end, s.length or end) - s.start)

    def _lengths(self) -> list[float | None]:
        """Each slide's own length: its own time, a video's part, else None (the slideshow's)."""
        out: list[float | None] = []
        for i, s in enumerate(self.slides):
            if s.seconds is not None and s.seconds <= 0.2:
                raise ValueError(f"Slide {i + 1}: the time must be more than 0.2 seconds.")
            if s.kind is ss.Kind.VIDEO and s.seconds is None:
                if s.length is None:
                    raise ValueError(
                        f"Slide {i + 1}: still reading the video - try again in a moment."
                    )
                if s.end is not None and s.end <= s.start:
                    raise ValueError(f"Slide {i + 1}: the part's end must be after its start.")
                out.append(self._part_length(s))
            else:
                out.append(s.seconds)
        return out

    def _plan(self) -> tuple[list[ss.Slide], list[ss.Join], ss.Music | None]:
        """The slideshow as set on the page (ValueError: a sentence saying what's wrong)."""
        default = self._show.default_seconds()
        rng = random.Random(len(self.slides))
        joins = self._show.joins(self.slides, rng)
        lengths, music = self._lengths(), self._music.music()
        if music is not None and self._music.fit.get():
            fixed = [
                None if s.kind is not ss.Kind.VIDEO and s.seconds is None else n
                for s, n in zip(self.slides, lengths, strict=True)
            ]
            span = sum(music.lengths) - music.offset
            seconds = ss.fit_to_music(
                fixed, joins, span, shortest=2 * max([j.overlap for j in joins] or [0]) + 0.5
            )
        else:
            seconds = [default if n is None else n for n in lengths]
        ss.check_joins(seconds, joins)
        default_motion = MOTIONS.code_of(self._show.motion.get(), RANDOM)
        moves = [m for m in MOTIONS if m not in (RANDOM, "static")]
        slides = [
            ss.Slide(
                kind=s.kind,
                path=s.path,
                seconds=n,
                motion=pick_motion(s.motion or default_motion, moves, rng),
                caption=s.caption if self._show.captions.get() else "",
                start=s.start,
                sound=s.kind is ss.Kind.VIDEO and s.sound and s.has_audio,
                card=s.card,
            )
            for s, n in zip(self.slides, seconds, strict=True)
        ]
        return slides, joins, music

    # ── Render and preview ───────────────────────────────────────────────────
    def _checked_plan(self) -> tuple[list[ss.Slide], list[ss.Join], ss.Music | None] | None:
        if not self.slides:
            dialogs.showwarning(
                t("common.warning"), t("slideshow.add_some_photos_gifs_or_videos_first")
            )
            return None
        missing = [
            s.path for s in self.slides if s.kind is not ss.Kind.CARD and not os.path.isfile(s.path)
        ]
        if missing:
            dialogs.showwarning(
                t("common.warning"), t("slideshow.missing_file_missing", missing=missing[0])
            )
            return None
        try:
            return self._plan()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return None

    def _render(self) -> None:
        plan = self._checked_plan()
        if plan is None:
            return
        slides, joins, music = plan
        inputs = [s.path for s in slides if s.path] + [p for p, _l in self._music.tracks]
        out = self.confirm_output(self.out_row.path or self._suggest(), inputs)
        if not out:
            return
        self.out_row.set(out)
        container = common.container_of(out)
        venc = self.encoder.video_encode(container)
        encode = ss.Encode(
            video=tuple(venc.args),
            pre_input=tuple(venc.pre_input),
            filter_suffix=venc.filter_suffix,
            audio=tuple(enc.default_audio(container)),
        )
        job = SlideshowJob(
            slides=slides,
            joins=joins,
            look=self._show.look(),
            music=music,
            on_beat=bool(music) and self._music.on_beat.get(),
            caption_style=self._show.caption_style(),
            encode=encode,
            ends=self._show.ends(),
        )
        total = ss.timeline([s.seconds for s in slides], joins)[1]
        look = job.look
        self.log_line(
            t(
                "slideshow.slides_slides_total_width_height_fps_fps",
                slides=len(slides),
                total=ff.format_time(total),
                width=look.width,
                height=look.height,
                fps=look.fps,
            )
        )
        common.queue_job(
            self,
            common.Job(name="Slideshow", out=out, work=job.run, duration=total, inputs=inputs),
        )

    @Slot()
    def preview_transition(self) -> None:
        """Play the selected slide into the next with its transition (small and quick)."""
        i = self._index()
        if i is None or i + 1 >= len(self.slides):
            dialogs.showinfo(t("btn.preview"), t("slideshow.select_a_slide_that_has_another_after"))
            return
        try:
            slides, joins, _music = self._plan()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        pair = [
            replace(s, seconds=min(s.seconds, 2.5), caption="", sound=False)
            for s in slides[i : i + 2]
        ]
        join = replace(joins[i], seconds=min(joins[i].seconds, 1.2))
        full = self._show.look()
        look = ss.Look(
            640,
            360 if full.width >= full.height else 640,
            "25",
            full.fit,
            full.zoom,
            full.background,
        )
        self.log_line(t("slideshow.preview_name", name=tr.LABELS.get(join.name, "a cut")))
        tasks.submit(
            partial(make_preview, pair, join, look),
            on_done=launch_preview,
            on_error=lambda exc: self.log_line(t("slideshow.preview_failed_exc", exc=exc)),
            name="SlideshowPreview",
        )
