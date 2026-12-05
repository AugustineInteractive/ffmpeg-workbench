"""Slideshow Maker: the page - the slide list (with its editor), the slideshow's
settings and music (tabs/social/slideshow/panels.py), planning and rendering."""

from __future__ import annotations

import os
import random
import tkinter as tk
from dataclasses import replace
from functools import partial
from tkinter import messagebox, ttk

from core import encoders as enc
from core import ffmpeg as ff
from core import tasks
from core.hardware import launch_preview
from core.i18n import t, t_or
from core.ops import slideshow as ss
from core.ops import transitions as tr
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, BaseTab
from tabs.kit.tktyped import linked_scrollbar
from tabs.social.slideshow.panels import MusicBox, ShowSettings, SlideEditor
from tabs.social.slideshow.shared import (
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
from tabs.widgets import output_section, scroll_body, surprise_button


class SlideshowMakerTab(BaseTab):
    """Photos, GIFs, clips and title cards into one video: transitions, captions, music."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.slides: list[Slide] = []
        self._build_ui()

    def _build_ui(self) -> None:
        header = self.make_header(
            self,
            t("tab.slideshow_maker"),
            t("slideshow.photos_gifs_video_clips_and_title_cards"),
            icon="🖼",
        )
        surprise_button(header, self.surprise)
        body = scroll_body(self)
        self._build_list(body)
        self._editor = SlideEditor(body, edited=self._edited, preview=self._preview_transition)
        self._show = ShowSettings(body)
        self._music = MusicBox(body, self.pick_sources)
        self.encoder, self.out_row = output_section(
            body, t("common.output_file"), ("h264", "hevc", "av1", "vp9"), suggest=self._suggest
        )
        self.btn_render = self.make_render_btn(
            body, t("slideshow.create_slideshow"), self._render, width=24
        )
        self.btn_render.pack(pady=px(8))
        self.console = self.make_console_block(body, height=5)
        self._selected()

    def _build_list(self, body: tk.Frame) -> None:
        top = tk.Frame(body)
        top.pack(fill="x", padx=px(20), pady=px(10, 4))
        left = tk.Frame(top)
        left.pack(side="left", fill="both", expand=True)
        cols = (("n", "#", 36), ("file", "Slide", 220), ("kind", "Kind", 60), ("time", "Time", 70))
        cols += (("trans", "Transition after", 170), ("caption", "Caption", 180))
        self.tree = ttk.Treeview(
            left, columns=[c[0] for c in cols], show="headings", height=9, selectmode="browse"
        )
        for c, label, w in cols:
            self.tree.heading(c, text=label)
            self.tree.column(c, width=px(w), anchor="w", stretch=c in ("file", "caption"))
        self.tree.pack(side="left", fill="both", expand=True)
        linked_scrollbar(left, self.tree).pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._selected)
        btns = tk.Frame(top)
        btns.pack(side="left", fill="y", padx=px(8, 0))
        for text, cmd in (
            (t_or("slideshow.add_photos_videos", "➕ Add photos / videos"), self._add_files),
            (t_or("slideshow.add_folder", "📁 Add folder"), self._add_folder),
            (t_or("slideshow.add_title_card", "🅰 Add title card"), self._add_card),
            ("⬆ Up", partial(self._move, -1)),
            (t_or("slideshow.down", "⬇ Down"), partial(self._move, 1)),
            (t_or("slideshow.remove", "🗑 Remove"), self._remove),
            (t_or("slideshow.clear", "🧹 Clear"), self._clear),
            (t_or("slideshow.sort_by_name", "🔤 Sort by name"), self._sort_name),
            (t_or("slideshow.sort_by_date", "🕑 Sort by date"), self._sort_date),
            (t_or("slideshow.shuffle", "🔀 Shuffle"), self._shuffle),
        ):
            tk.Button(
                btns, text=text, relief="flat", anchor="w", width=20, cursor="hand2", command=cmd
            ).pack(fill="x", pady=px(1))
        self.count_lbl = tk.Label(btns, text=t("slideshow.0_slides"), fg=CLR["fgdim"])
        self.count_lbl.pack(pady=px(6, 0))

    def surprise(self) -> None:
        """🎲 Surprise me: a random transition, slide motion, background and caption font."""
        self._show.surprise()

    # ── The slide list ───────────────────────────────────────────────────────

    def _time_text(self, s: Slide) -> str:
        if s.seconds is not None:
            return f"{s.seconds:g}s"
        if s.kind is ss.Kind.VIDEO:
            return "…" if s.length is None else f"{self._part_length(s):.1f}s"
        return "default"

    def _list_values(self, i: int) -> tuple[object, ...]:
        s = self.slides[i]
        trans = "" if i == len(self.slides) - 1 else TRANSITIONS.get(s.transition or "", "default")
        return (i + 1, s.name, KIND_NAMES[s.kind], self._time_text(s), trans, s.caption)

    def _refresh_list(self, select: int | None = None) -> None:
        self.tree.delete(*self.tree.get_children())
        for i in range(len(self.slides)):
            self.tree.insert("", "end", iid=str(i), values=self._list_values(i))
        if select is not None and 0 <= select < len(self.slides):
            self.tree.selection_set(str(select))
            self.tree.see(str(select))
        n = len(self.slides)
        self.count_lbl.config(text=t("slideshow.n_slide_value", n=n, value="s" if n != 1 else ""))

    def _index(self) -> int | None:
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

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
        if self.winfo_exists():
            self._refresh_list(self._index())

    def load_file(self, path: str) -> bool:
        return self.add_paths([path]) > 0

    def _add_files(self) -> None:
        self.add_paths(self.pick_sources("media"))

    def _add_folder(self) -> None:
        from tabs.kit import dialogs

        d = dialogs.ask_directory(parent=self)
        if d:
            files = sorted((os.path.join(d, f) for f in os.listdir(d)), key=natural_key)
            if not self.add_paths(files):
                messagebox.showinfo(
                    t("common.warning"),
                    t("slideshow.no_photos_gifs_or_videos_found_in"),
                    parent=self,
                )

    def _add_card(self) -> None:
        i = self._index()
        at = 0 if i is None else i + 1
        self.slides.insert(
            at, Slide("", ss.Kind.CARD, card=ss.Card(t_or("slideshow.title", "Title"), ""))
        )
        self._refresh_list(at)

    def _move(self, delta: int) -> None:
        i = self._index()
        if i is None or not 0 <= i + delta < len(self.slides):
            return
        self.slides[i], self.slides[i + delta] = self.slides[i + delta], self.slides[i]
        self._refresh_list(i + delta)

    def _remove(self) -> None:
        i = self._index()
        if i is not None:
            del self.slides[i]
            self._refresh_list(min(i, len(self.slides) - 1))

    def _clear(self) -> None:
        self.slides.clear()
        self._refresh_list()

    def _sort_name(self) -> None:
        self.slides.sort(key=name_key)
        self._refresh_list()

    def _sort_date(self) -> None:
        self.slides.sort(key=date_key)
        self._refresh_list()

    def _shuffle(self) -> None:
        random.shuffle(self.slides)
        self._refresh_list()

    def _selected(self, *_: tk.Event[tk.Misc]) -> None:
        i = self._index()
        self._editor.show(self.slides[i] if i is not None else None)

    def _edited(self) -> None:
        """A field of the selected slide changed: store it."""
        i = self._index()
        if self._editor.loading or i is None:
            return
        self._editor.store(self.slides[i])
        self.tree.item(str(i), values=self._list_values(i))

    def set_music(self, paths_and_lengths: list[tuple[str, float]]) -> None:
        """Use these (file, length) tracks (tests, and drops onto the page)."""
        self._music.set(paths_and_lengths)

    # ── Planning ─────────────────────────────────────────────────────────────

    def _suggest(self) -> str:
        first = next((s.path for s in self.slides if s.path), "")
        if first:
            return os.path.join(os.path.dirname(first), "slideshow.mp4")
        from core.paths import user_videos_dir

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

    def _render(self) -> None:
        if not self.slides:
            messagebox.showwarning(
                t("common.warning"),
                t("slideshow.add_some_photos_gifs_or_videos_first"),
                parent=self,
            )
            return
        missing = [
            s.path for s in self.slides if s.kind is not ss.Kind.CARD and not os.path.isfile(s.path)
        ]
        if missing:
            messagebox.showwarning(
                t("common.warning"),
                t("slideshow.missing_file_missing", missing=missing[0]),
                parent=self,
            )
            return
        try:
            slides, joins, music = self._plan()
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        inputs = [s.path for s in slides if s.path] + [p for p, _l in self._music.tracks]
        out = self.out_row.path or self._suggest()
        out = self.confirm_output(out, inputs)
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
        self.log(
            self.console,
            t(
                "slideshow.slides_slides_total_width_height_fps_fps",
                slides=len(slides),
                total=ff.format_time(total),
                width=look.width,
                height=look.height,
                fps=look.fps,
            ),
        )
        common.queue_job(
            self,
            common.Job(name="Slideshow", out=out, work=job.run, duration=total, inputs=inputs),
            btn=self.btn_render,
            console=self.console,
        )

    def _preview_transition(self) -> None:
        """Play the selected slide into the next with its transition (small and quick)."""
        i = self._index()
        if i is None or i + 1 >= len(self.slides):
            messagebox.showinfo(
                t("btn.preview"), t("slideshow.select_a_slide_that_has_another_after"), parent=self
            )
            return
        try:
            slides, joins, _music = self._plan()
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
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
        self.log(self.console, t("slideshow.preview_name", name=tr.LABELS.get(join.name, "a cut")))
        tasks.submit(
            partial(make_preview, pair, join, look),
            on_done=launch_preview,
            on_error=self._preview_failed,
            name="SlideshowPreview",
        )

    def _preview_failed(self, exc: BaseException) -> None:
        self.log(self.console, t("slideshow.preview_failed_exc", exc=exc))
