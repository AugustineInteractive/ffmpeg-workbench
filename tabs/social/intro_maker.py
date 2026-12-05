"""
tabs/social/intro_maker.py  -  Intro / Outro Maker

Make a title card (bumper) and optionally put it before and/or after a video.

* Backgrounds: solid colour, real gradients (linear or radial), black, or any
  image / video (cover-fitted, looped).
* Title + subtitle in any bundled font with fade, slide, zoom or typewriter
  animation (rendered by libass - see core/ass.py), fade from/to black.
* Optional music, trimmed and faded to the card length.
* Attaching uses one normalising concat pass (core/concat.py): the card is
  made at the video's own size and frame rate, audio is kept on both parts,
  and mismatched inputs can no longer corrupt the result.
"""

from __future__ import annotations

import base64
import os
import tkinter as tk
from collections.abc import Callable, Mapping
from tkinter import messagebox, ttk
from typing import ClassVar, Literal

from core import ass, tasks
from core import encoders as enc
from core import ffmpeg as ff
from core.i18n import Choices, Labels, t, t_or
from core.ops import intro_card as ic
from core.ops.intro_card import Background, Card, card_script
from core.ops.shared import frame_rate
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, UI_FONT, BaseTab, add_tooltip, form_row
from tabs.kit import dialogs
from tabs.kit.tktyped import draw_image, on_write
from tabs.kit.widgets import ColourButton
from tabs.widgets import FileRow, output_section, pick_other, scroll_body, surprise_button

BACKGROUNDS = Labels(
    "intro_maker.backgrounds",
    {
        "solid": "Solid colour",
        "gradient": "Gradient",
        "black": "Black",
        "file": "Image or video file",
    },
)
GRADIENTS = Labels(
    "intro_maker.gradients",
    {
        "horizontal": "Left → right",
        "vertical": "Top → bottom",
        "diagonal": "Diagonal",
        "radial": "Radial (from centre)",
    },
)
ANIMATIONS = Labels(
    "intro_maker.animations",
    {
        "fade": "Fade in / out",
        "slide": "Slide up",
        "zoom": "Zoom in",
        "typewriter": "Typewriter",
        "static": "No animation",
    },
)
POSITIONS = Labels(
    "intro_maker.positions", {"centre": "Centre", "lower": "Lower third", "top": "Top"}
)
SIZES = Choices("intro_maker.sizes", {"Medium": 1.0, "Large": 1.3, "Huge": 1.7, "Small": 0.75})
RESOLUTIONS = Choices(
    "intro_maker.resolutions",
    {
        "1920×1080 (Full HD)": (1920, 1080),
        "3840×2160 (4K)": (3840, 2160),
        "1280×720 (HD)": (1280, 720),
        "1080×1920 (vertical 9:16)": (1080, 1920),
        "1080×1080 (square)": (1080, 1080),
    },
)
LOGO_PLACES = Labels(
    "intro_maker.logo_places",
    {
        "text": "With the text",
        "top_left": "Top-left corner",
        "top_right": "Top-right corner",
        "bottom_right": "Bottom-right corner",
    },
)
ATTACH = Labels(
    "intro_maker.attach",
    {
        "none": "Just make the card",
        "before": "Put it before the video (intro)",
        "after": "Put it after the video (outro)",
        "both": "Before and after",
    },
)


class CardDesign:
    """The "Card" box: the title and subtitle, font and size, animation and place,
    colours, the background, the length and frame rate, the size made, fading
    and music (*changed* after any, for the preview)."""

    def __init__(self, left: tk.Frame, changed: Callable[[], object]) -> None:
        self._changed = changed
        design = tk.LabelFrame(left, text=t("intro_maker.card"), padx=px(10), pady=px(6))
        design.pack(fill="x")

        self.title_var = tk.StringVar(value=t_or("intro_maker.sample.my_channel", "My Channel"))
        self.sub_var = tk.StringVar(
            value=t_or("intro_maker.sample.subscribe_for_more", "Subscribe for more")
        )
        form_row(
            design,
            0,
            t("chapter_markers.title"),
            tk.Entry(design, textvariable=self.title_var, width=34),
            label_width=13,
            pady=2,
        )
        form_row(
            design,
            1,
            t("slideshow.subtitle_2"),
            tk.Entry(design, textvariable=self.sub_var, width=34),
            label_width=13,
            pady=2,
        )
        self.font_var = tk.StringVar(value="Montserrat")
        self.size_var = tk.StringVar(value=SIZES.label("Medium"))
        form_row(
            design,
            2,
            t("hard_subber.font_label"),
            ttk.Combobox(
                design,
                textvariable=self.font_var,
                values=ass.families(),
                state="readonly",
                width=16,
            ),
            ttk.Combobox(
                design, textvariable=self.size_var, values=list(SIZES), state="readonly", width=8
            ),
            label_width=13,
            pady=2,
        )
        self.anim_var = tk.StringVar(value=ANIMATIONS["fade"])
        self.pos_var = tk.StringVar(value=POSITIONS["centre"])
        form_row(
            design,
            3,
            t("intro_maker.animation"),
            ttk.Combobox(
                design,
                textvariable=self.anim_var,
                values=list(ANIMATIONS.values()),
                state="readonly",
                width=16,
            ),
            ttk.Combobox(
                design,
                textvariable=self.pos_var,
                values=list(POSITIONS.values()),
                state="readonly",
                width=12,
            ),
            label_width=13,
            pady=2,
        )
        self._build_colours(design)
        self._build_background(design)
        self._build_size(design)

    def _build_colours(self, design: tk.LabelFrame) -> None:
        """The text's colours."""
        self.text_btn = ColourButton(
            design, "#FFFFFF", text=t("intro_maker.text_colour"), width=12, on_change=self._recolour
        )
        self.accent_btn = ColourButton(
            design,
            "#FFB300",
            text=t("intro_maker.subtitle_outline"),
            width=14,
            on_change=self._recolour,
        )
        form_row(
            design,
            4,
            t("intro_maker.colours"),
            self.text_btn,
            self.accent_btn,
            label_width=13,
            pady=2,
        )

    def _build_background(self, design: tk.LabelFrame) -> None:
        """Black, a colour, a gradient or a picture or video; the length and frame rate."""
        self.bg_var = tk.StringVar(value=BACKGROUNDS["gradient"])
        self.grad_var = tk.StringVar(value=GRADIENTS["diagonal"])
        bg_box = ttk.Combobox(
            design,
            textvariable=self.bg_var,
            values=list(BACKGROUNDS.values()),
            state="readonly",
            width=16,
        )
        bg_box.bind("<<ComboboxSelected>>", lambda _e: self.bg_changed())
        self.grad_box = ttk.Combobox(
            design,
            textvariable=self.grad_var,
            values=list(GRADIENTS.values()),
            state="readonly",
            width=16,
        )
        form_row(
            design, 5, t("green_key.background"), bg_box, self.grad_box, label_width=13, pady=2
        )
        self.c1_btn = ColourButton(
            design, "#1E1E2E", text=t("intro_maker.colour_1"), width=10, on_change=self._recolour
        )
        self.c2_btn = ColourButton(
            design, "#7C3AED", text=t("intro_maker.colour_2"), width=10, on_change=self._recolour
        )
        form_row(design, 6, "", self.c1_btn, self.c2_btn, label_width=13, pady=2)
        self.bg_row = FileRow(
            design,
            t("intro_maker.background_file_label"),
            kind="visual",
            label_width=17,
            width=30,
            on_change=lambda _p: self._changed(),
        )
        self.bg_row.grid(row=7, column=0, columnspan=4, sticky="we")
        self.dur_var = tk.StringVar(value="5")
        self.fps_var = tk.StringVar(value="30")
        form_row(
            design,
            8,
            t("gif_maker.length_s"),
            tk.Entry(design, textvariable=self.dur_var, width=6),
            ttk.Combobox(
                design,
                textvariable=self.fps_var,
                values=["24", "25", "30", "50", "60"],
                state="readonly",
                width=5,
            ),
            label_width=13,
            pady=2,
        )

    def _build_size(self, design: tk.LabelFrame) -> None:
        """The size made, fading from and to black, and music."""
        self.res_var = tk.StringVar(value=next(iter(RESOLUTIONS)))
        form_row(
            design,
            9,
            t("hard_subber.size_label"),
            ttk.Combobox(
                design,
                textvariable=self.res_var,
                values=list(RESOLUTIONS),
                state="readonly",
                width=26,
            ),
            label_width=13,
            pady=2,
        )
        self.fade_var = tk.BooleanVar(value=True)
        form_row(
            design,
            10,
            "",
            tk.Checkbutton(
                design,
                text=t("intro_maker.fade_from_to_black"),
                variable=self.fade_var,
                command=self._changed,
            ),
            label_width=13,
            pady=2,
        )
        self.music_row = FileRow(
            design, t("intro_maker.music_optional"), kind="audio", label_width=17, width=30
        )
        self.music_row.grid(row=11, column=0, columnspan=4, sticky="we")
        self._build_logo(design)
        for var in (
            self.title_var,
            self.sub_var,
            self.font_var,
            self.size_var,
            self.anim_var,
            self.pos_var,
            self.grad_var,
            self.dur_var,
            self.res_var,
        ):
            on_write(var, lambda: self._changed())

    def _build_logo(self, design: tk.LabelFrame) -> None:
        """A picture on the card (a channel logo) and where it goes."""
        self.logo_row = FileRow(
            design,
            t("intro_maker.logo_optional"),
            kind="image",
            label_width=17,
            width=30,
            on_change=lambda _p: self._changed(),
        )
        self.logo_row.grid(row=12, column=0, columnspan=4, sticky="we")
        self.logo_place_var = tk.StringVar(value=LOGO_PLACES["text"])
        place = ttk.Combobox(
            design,
            textvariable=self.logo_place_var,
            values=list(LOGO_PLACES.values()),
            state="readonly",
            width=26,
        )
        form_row(design, 13, t("intro_maker.logo_place"), place, label_width=13, pady=2)
        add_tooltip(place, t("intro_maker.logo_place_tip"))
        on_write(self.logo_place_var, lambda: self._changed())

    def surprise(self) -> None:
        """A random animation, font and place, on a fresh gradient whose colours
        go together (dark enough for white text)."""
        import colorsys
        import random

        def hexed(h: float, s: float, v: float) -> str:
            r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
            return f"#{int(r * 255):02X}{int(g * 255):02X}{int(b * 255):02X}"

        hue = random.random()
        self.c1_btn.set(hexed(hue, 0.65, 0.22))
        self.c2_btn.set(hexed(hue + random.uniform(0.08, 0.35), 0.7, 0.55))
        self.accent_btn.set(hexed(hue + 0.5, 0.75, 0.95))
        self.text_btn.set("#FFFFFF")
        self.bg_var.set(BACKGROUNDS["gradient"])
        self.anim_var.set(pick_other(list(ANIMATIONS.values()), self.anim_var.get()))
        self.pos_var.set(pick_other(list(POSITIONS.values()), self.pos_var.get()))
        self.font_var.set(pick_other(ass.families(), self.font_var.get()))
        self.bg_changed()
        self._changed()

    def _recolour(self, _colour: str) -> None:
        self._changed()

    def bg_changed(self) -> None:
        kind = self.bg_kind()
        states: dict[str, tuple[Literal["normal", "disabled"], ...]] = {
            "gradient": ("normal", "normal", "normal"),
            "solid": ("disabled", "normal", "disabled"),
            "black": ("disabled", "disabled", "disabled"),
            "file": ("disabled", "disabled", "disabled"),
        }
        state = states[kind]
        self.grad_box.config(state="readonly" if state[0] == "normal" else "disabled")
        self.c1_btn.config(state=state[1])
        self.c2_btn.config(state=state[2])
        self.bg_row.entry.config(state="normal" if kind == "file" else "disabled")
        self._changed()

    def _key(self, table: Mapping[str, str], var: tk.StringVar, default: str) -> str:
        return next((k for k, v in table.items() if v == var.get()), default)

    def bg_kind(self) -> str:
        return self._key(BACKGROUNDS, self.bg_var, "solid")

    def look(self, w: int, h: int) -> ic.CardLook:
        """How the *w* x *h* card is made: its background, fading, music and logo."""
        bg = Background(
            self.bg_kind(),
            self.c1_btn.colour,
            self.c2_btn.colour,
            self._key(GRADIENTS, self.grad_var, "horizontal"),
            self.bg_row.path,
        )
        logo = None
        if self.logo_row.path:
            place = self._key(LOGO_PLACES, self.logo_place_var, "text")
            logo = ic.logo_spot(self._card(), w, h, self.logo_row.path, place)
        return ic.CardLook(
            background=bg, fade=self.fade_var.get(), music=self.music_row.path, logo=logo
        )

    def length(self) -> float:
        """The card's length (ValueError, said to the person, when it can't be made)."""
        dur = common.number(self.dur_var.get(), t("intro_maker.length"), 0.5, 120)
        title = self.title_var.get()
        if not title.strip() and not self.sub_var.get().strip():
            raise ValueError("Enter a title or subtitle.")
        return dur

    def script(self, w: int, h: int, dur: float) -> ass.Script:
        return card_script(self._card(), w, h, dur)

    def _card(self) -> Card:
        return Card(
            title=self.title_var.get(),
            subtitle=self.sub_var.get(),
            font=self.font_var.get(),
            scale=SIZES.get(self.size_var.get(), 1.0),
            colour=self.text_btn.colour,
            accent=self.accent_btn.colour,
            animation=self._key(ANIMATIONS, self.anim_var, "fade"),
            position=self._key(POSITIONS, self.pos_var, "centre"),
        )


class IntroMakerTab(BaseTab):
    #: the names Builder recipes saved these settings under before they moved into the card
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "card.anim_var": "anim_var",
        "card.bg_var": "bg_var",
        "card.dur_var": "dur_var",
        "card.fade_var": "fade_var",
        "card.font_var": "font_var",
        "card.fps_var": "fps_var",
        "card.grad_var": "grad_var",
        "card.pos_var": "pos_var",
        "card.res_var": "res_var",
        "card.size_var": "size_var",
        "card.sub_var": "sub_var",
        "card.title_var": "title_var",
        "card.bg_row.var": "bg_row.var",
        "card.music_row.var": "music_row.var",
    }

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._photo: tk.PhotoImage | None = None
        self._preview_job: str | None = None
        self._build_ui()

    # ── UI ───────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        body, left = self._build_header()
        self.card = CardDesign(left, self._schedule)
        self._build_attach(body)
        self._build_render(body)

    def _build_header(self) -> tuple[tk.Frame, tk.Frame]:
        header = self.make_header(
            self,
            t("tab.intro_outro_maker"),
            t("intro_maker.title_cards_with_animated_text_on_their"),
            icon="🎬",
        )
        surprise_button(header, self.surprise)
        body = scroll_body(self)

        top = tk.Frame(body)
        top.pack(fill="x", padx=px(20), pady=px(10, 4))
        left = tk.Frame(top)
        left.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(
            top,
            width=px(384),
            height=px(216),
            bg="#000000",
            highlightthickness=px(1),
            highlightbackground=CLR["border"],
        )
        self.canvas.pack(side="right", padx=px(10, 0))
        return body, left

    def _build_attach(self, body: tk.Frame) -> None:
        att = tk.LabelFrame(
            body, text=t("intro_maker.attach_to_a_video_optional"), padx=px(10), pady=px(6)
        )
        att.pack(fill="x", padx=px(20), pady=px(6))
        self.attach_var = tk.StringVar(value=ATTACH["none"])
        ttk.Combobox(
            att,
            textvariable=self.attach_var,
            values=list(ATTACH.values()),
            state="readonly",
            width=34,
        ).pack(anchor="w")
        self.main_row = FileRow(att, t("intro_maker.main_video"), label_width=13)
        self.main_row.pack(fill="x", pady=px(4, 0))
        tk.Label(
            att,
            text=t("intro_maker.when_attaching_the_card_is_made_at"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(anchor="w")

        self.encoder, self.out_row = output_section(
            body,
            t("common.output_file"),
            ("h264", "hevc", "av1", "vp9", "prores"),
            suggest=self._suggest,
        )

    def _build_render(self, body: tk.Frame) -> None:
        self.btn_render = self.make_render_btn(
            body, t("intro_maker.create"), self._render, width=24
        )
        self.btn_render.pack(pady=px(8))
        self.console = self.make_console_block(body, height=5)
        self.card.bg_changed()

    def surprise(self) -> None:
        """🎲 Surprise me: a random look for the card."""
        self.card.surprise()

    def attach_key(self) -> str:
        return next((k for k, v in ATTACH.items() if v == self.attach_var.get()), "none")

    def load_file(self, path: str) -> bool:
        """A dropped file: a video becomes the main video (as an intro, unless
        attaching was already chosen), a picture the background, audio the music."""
        kind = dialogs.kind_of(path)
        if kind == "video":
            self.main_row.var.set(path)
            if self.attach_key() == "none":
                self.attach_var.set(ATTACH["before"])
        elif kind == "image":
            self.card.bg_var.set(BACKGROUNDS["file"])
            self.card.bg_changed()
            self.card.bg_row.var.set(path)
        elif kind == "audio":
            self.card.music_row.var.set(path)
        else:
            return False
        self._schedule()
        return True

    def _suggest(self) -> str:
        main = self.main_row.path
        if main and self.attach_key() != "none":
            return self.suggest_output(
                main, "with_intro" if self.attach_key() != "after" else "with_outro"
            )
        from core.paths import user_videos_dir

        return os.path.join(user_videos_dir(), "title_card.mp4")

    # ── preview ──────────────────────────────────────────────────────────────

    def _schedule(self) -> None:
        if self._preview_job is not None:
            self.after_cancel(self._preview_job)
        self._preview_job = self.after(400, self._preview)

    def _preview(self) -> None:
        self._preview_job = None
        try:
            dur = self.card.length()
        except ValueError:
            return
        w, h = RESOLUTIONS.get(self.card.res_var.get(), (1920, 1080))
        from core.paths import temp_dir

        work = temp_dir("intro_preview_")
        path = self.card.script(w, h, dur).write(os.path.join(work, "card.ass"))
        at = min(dur * 0.6, 2.5)
        cmd = ic.preview_cmd(
            self.card.look(w, h),
            w,
            h,
            str(int(self.card.fps_var.get() or 30)),
            dur,
            path,
            at,
            (px(384), px(216)),
        )

        def work_fn() -> bytes | None:
            try:
                r = ff.capture(cmd, timeout=60, text=False)
                return r.stdout if r.returncode == 0 and r.stdout.startswith(b"\x89PNG") else None
            finally:
                import shutil

                shutil.rmtree(work, ignore_errors=True)

        def show(png: bytes | None) -> None:
            if not png or not self.winfo_exists():
                return
            self._photo = tk.PhotoImage(master=self, data=base64.b64encode(png).decode("ascii"))
            self.canvas.delete("all")
            draw_image(self.canvas, px(192), px(108), self._photo)

        tasks.submit(work_fn, on_done=show, name="IntroPreview")

    # ── render ───────────────────────────────────────────────────────────────

    def _inputs(self, main: str) -> list[str]:
        """The files the result is made from (never written over)."""
        card = self.card
        files = (main, card.bg_row.path, card.music_row.path, card.logo_row.path)
        return [p for p in files if p]

    def _pictures_ok(self) -> bool:
        """The background file (when chosen) and the logo can be read; if not, said."""
        bg = self.card.bg_row.path
        if self.card.bg_kind() == "file" and (
            common.check_source(self, bg, need_video=True, what="Background") is None
        ):
            return False
        logo = self.card.logo_row.path
        return not logo or common.check_source(self, logo, need_video=True, what="Logo") is not None

    def _render(self) -> None:
        try:
            dur = self.card.length()
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        mode = self.attach_key()
        main = self.main_row.path
        main_info = None
        if mode != "none":
            main_info = common.check_source(self, main, what="Main video")
            if main_info is None:
                return
        if not self._pictures_ok():
            return
        out = self.out_row.path or self._suggest()
        out = self.confirm_output(out, self._inputs(main))
        if not out:
            return
        self.out_row.set(out)
        container = common.container_of(out)
        venc = self.encoder.video_encode(container)
        if main_info is not None:
            w, h = common.even_size(main_info)
            fps = frame_rate(main_info)
        else:
            w, h = RESOLUTIONS.get(self.card.res_var.get(), (1920, 1080))
            fps = self.card.fps_var.get() or "30"
        script = self.card.script(w, h, dur)
        total = dur * (2 if mode == "both" else 1) + (main_info.duration if main_info else 0)

        job = ic.IntroJob(
            look=self.card.look(w, h),
            script=script,
            attach=mode,
            main=main,
            size=(w, h),
            fps=str(fps),
            duration=dur,
            venc=venc,
            audio_codec=enc.default_audio_for(container),
        )

        self.log(
            self.console,
            f"Card {w}×{h} @ {fps} fps, {dur:g}s"
            + (f" → {ATTACH[mode].lower()}" if mode != "none" else ""),
        )
        common.queue_job(
            self,
            common.Job(
                name="Intro/Outro",
                out=out,
                work=job.run,
                duration=total,
                inputs=self._inputs(main),
            ),
            btn=self.btn_render,
            console=self.console,
        )
