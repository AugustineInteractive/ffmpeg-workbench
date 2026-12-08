"""
tabs/kit/effect_lab.py - Special Effects' "Stylize" and "Distort & time" pages.

One page per group of effects from core/ops/fxlab.py: the list of effects on
the left; on the right what the chosen one does, a before/after preview, its
settings (made from the effect's own list), where it goes (the whole video, or
only between two times, fading in and out) and the render button.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING, NamedTuple

from core import ffmpeg as ff
from core.i18n import Labels, t, t_or
from core.ops import fxlab as fl
from core.ops.shared import RenderJob
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.time_fields import frame_button, seconds_text
from tabs.kit.tktyped import colour_row, linked_scrollbar, selected_rows
from tabs.kit.widgets import ColourButton
from tabs.widgets import CompareView, FileRow, output_section, scroll_body

if TYPE_CHECKING:
    from tabs.base_tab import BaseTab

NAMES = Labels(
    "fxlab.names",
    {
        "noir": "Noir black & white",
        "sepia": "Sepia",
        "duotone": "Duotone",
        "film": "Film looks",
        "teal_orange": "Teal & orange",
        "thermal": "Thermal camera",
        "negative": "Negative",
        "posterize": "Posterize",
        "cartoon": "Cartoon",
        "sketch": "Pencil sketch",
        "neon": "Neon edges",
        "emboss": "Emboss",
        "glow": "Glow",
        "dreamy": "Dreamy soft focus",
        "old_film": "Old film",
        "crt": "Old TV (CRT)",
        "pixelate": "Pixelate",
        "rainbow": "Rainbow colour cycle",
        "kaleidoscope": "Kaleidoscope",
        "mirror": "Mirror",
        "swirl": "Swirl",
        "ripple": "Ripple",
        "fisheye": "Fisheye / pinch",
        "tiles": "Video wall",
        "kaleido_tiles": "Kaleido tiles",
        "shuffle_tiles": "Shuffled tiles",
        "colour_splash": "Colour splash",
        "infrared": "Infrared",
        "solarize": "Solarize",
        "night_vision": "Night vision",
        "security_cam": "Security camera",
        "hologram": "Hologram",
        "underwater": "Underwater",
        "halftone": "Halftone dots",
        "led": "LED screen",
        "watercolour": "Watercolour",
        "pop_art": "Pop art",
        "spotlight": "Spotlight",
        "miniature": "Miniature (tilt-shift)",
        "glitch": "Digital glitch",
        "static": "TV static",
        "rain": "Rain",
        "snow": "Snow",
        "frosted": "Frosted glass",
        "pixel_smear": "Pixel smear",
        "spin": "Spin",
        "zoom_blur": "Zoom blur",
        "droste": "Droste (picture in picture forever)",
        "time_echo": "Time echo",
        "motion_xray": "Motion X-ray",
        "trails": "Light trails",
        "ghost": "Ghosting (motion blur)",
        "strobe": "Strobe",
        "step_print": "Step-print (choppy)",
        "vhs": "VHS tape",
        "retro": "Retro console",
        "cinema": "Cinema widescreen",
        "light_leak": "Light leaks",
        "chromatic": "Chromatic aberration",
        "shake": "Camera shake",
        "zoom_pulse": "Zoom pulse",
        "heat_haze": "Heat haze",
        "delay_grid": "Delay grid",
        "tiny_planet": "Tiny planet",
        "speed_lines": "Speed lines",
    },
)
BLURBS = Labels(
    "fxlab.blurbs",
    {
        "noir": "Black and white with punchy contrast, like an old detective film.",
        "sepia": "Warm brown tones of an old photograph.",
        "duotone": "Every shade becomes a mix of two colours you choose.",
        "film": "Classic film-processing looks: vintage, cross-processed, negative and more.",
        "teal_orange": "The blockbuster look: cool shadows, warm skin and highlights.",
        "thermal": "Brightness shown as heat colours, like a thermal camera.",
        "negative": "Every colour turned inside out.",
        "posterize": "Fewer, flatter colours, like a screen print.",
        "cartoon": "Flat colours with dark outlines, like a comic.",
        "sketch": "Pencil lines on white paper - or on a faded copy of the picture.",
        "neon": "Only the outlines, glowing in their own colours on black.",
        "emboss": "A raised, stamped-metal relief.",
        "glow": "Bright parts bloom and glow softly.",
        "dreamy": "Soft, hazy and light, like a dream sequence.",
        "old_film": "Sepia, grain, flicker and dark corners of a worn film reel.",
        "crt": "Scan lines, a curved screen and colour fringes of an old TV.",
        "pixelate": "Big square pixels, like an 8-bit game.",
        "rainbow": "The colours keep turning round the rainbow.",
        "kaleidoscope": "Mirrored wedges around the centre, turning slowly if you like.",
        "mirror": "One half (or a quarter) reflected onto the rest.",
        "swirl": "A whirlpool twist around the middle.",
        "ripple": "Waves running through the picture, like water.",
        "fisheye": "Bulge the middle out like a fisheye lens, or pinch it in.",
        "tiles": "The video repeated in a grid, like a wall of screens.",
        "kaleido_tiles": "A part of the video repeated in a grid, every other tile mirrored: "
        "a kaleidoscope pattern made of that part, drifting across it as it plays.",
        "shuffle_tiles": "The picture cut into pieces and put back in a muddled order, "
        "like a jumbled puzzle.",
        "colour_splash": "One colour stays, everything else turns black and white.",
        "infrared": "Infrared film: leaves and grass glow pink - or white in black and white.",
        "solarize": "Bright parts turn inside out, like an over-exposed darkroom print.",
        "night_vision": "Green, grainy night-vision goggles - with binocular circles if you like.",
        "security_cam": "Grainy, low-res, choppy CCTV with a camera number and the time.",
        "hologram": "A flickering sci-fi hologram, in the colour you choose.",
        "underwater": "Blue-green water, swaying gently, with rippling light.",
        "halftone": "Printed comic-book dots: bigger where the picture is darker.",
        "led": "Seen on a giant LED screen, every pixel a little light.",
        "watercolour": "Soft washes of colour with fine painted edges.",
        "pop_art": "Four copies side by side in loud screen-print colours.",
        "spotlight": "Darkness all round, light on one spot - still, or wandering.",
        "miniature": "Blurred top and bottom make real places look like a tiny model.",
        "glitch": "Slices of the picture jump sideways, with colour fringes.",
        "static": "Old-TV snow and hiss, bursting in now and then.",
        "rain": "Rain streaks falling over a gloomier picture.",
        "snow": "Snowflakes drifting down over the video.",
        "frosted": "Seen through bumpy frosted glass - still, or shimmering.",
        "pixel_smear": "From one line on, the pixels smear out to the edge - still, or sweeping.",
        "spin": "The picture turns round and round, or rocks from side to side.",
        "zoom_blur": "Rushing towards the middle: warp-speed streaks.",
        "droste": "The picture inside itself, smaller and smaller, like two facing mirrors.",
        "time_echo": "Fading copies of a moment ago follow every move.",
        "motion_xray": "Only what moves lights up, glowing in the colour you choose.",
        "trails": "Bright moving things leave glowing trails behind them.",
        "ghost": "Frames blend into each other: dreamy motion blur.",
        "strobe": "Rhythmic white or black flashes.",
        "step_print": "Fewer frames per second: jerky, stop-motion style movement.",
        "vhs": "A worn video tape: soft picture, colours bleeding sideways, grain and a "
        "tracking band rolling through, with PLAY in the corner.",
        "retro": "Chunky pixels in the four colours of an old handheld or computer screen.",
        "cinema": "Black bars for a wide film shape, with a film colour grade.",
        "light_leak": "Warm light spilling in from the edges and drifting, like film that "
        "let light in.",
        "chromatic": "Red and blue pulled apart towards the edges, like a cheap lens - "
        "steady or pulsing.",
        "shake": "The camera shaking: a gentle handheld sway or an earthquake's jolts.",
        "zoom_pulse": "The picture punches in on every beat, like a music video. Set the "
        "beats per minute to your music.",
        "heat_haze": "Air shimmering over hot ground.",
        "delay_grid": "The video in a grid, every tile a little behind the one before.",
        "tiny_planet": "The picture wrapped round into a little planet - or turned inside "
        "out into a tunnel. Works best with sky at the top and ground at the bottom.",
        "speed_lines": "Comic-book lines rushing in from the edges towards a point you choose, "
        "for a punch, a shock or a burst of speed.",
    },
)
PARAMS = Labels(
    "fxlab.params",
    {
        "contrast": "Contrast:",
        "brightness": "Brightness:",
        "amount": "Amount:",
        "shadows": "Shadows colour:",
        "highlights": "Highlights colour:",
        "look": "Look:",
        "palette": "Palette:",
        "levels": "Colours per channel:",
        "lines": "Lines:",
        "detail": "Detail:",
        "paper": "Paper:",
        "glow": "Glow:",
        "strength": "Strength:",
        "colour": "Colour:",
        "size": t_or("effect_lab.size", "Size:"),
        "softness": "Softness:",
        "age": "Age:",
        "curve": "Screen curve:",
        "block": "Pixel size:",
        "speed": "Speed:",
        "saturation": "Saturation:",
        "segments": "Segments:",
        "spin": "Spin:",
        "zoom": "Zoom:",
        "side": "Keep:",
        "twist": "Twist:",
        "radius": "Radius:",
        "height": "Wave height (%):",
        "waves": "Waves:",
        "direction": "Waves:",
        "bulge": "Bulge (− pinches):",
        "tiles": "Tiles across:",
        "piece": "Piece size (% of the picture):",
        "style": "Style:",
        "flicker": "Flicker:",
        "pulse": "Pulse:",
        "cycle": "Colour cycle:",
        "cx": "Centre - across (%):",
        "cy": "Centre - down (%):",
        "tint": "Colours:",
        "flash_length": "Flash length:",
        "range": "How close a colour counts:",
        "threshold": "Turn above:",
        "gain": "Brightness gain:",
        "noise": "Grain:",
        "view": "View:",
        "stamp": "Time stamp:",
        "camera": "Camera number:",
        "depth": "Depth:",
        "light": "Rippling light:",
        "columns": "Dots across:",
        "ink": "Ink:",
        "gap": "Gap between lights:",
        "wash": "Wash:",
        "edges": "Edges:",
        "darkness": "Darkness:",
        "motion": "Movement:",
        "focus": "In focus at (% down):",
        "band": "Sharp band (%):",
        "blur": "Blur:",
        "shift": "Jump size:",
        "glitches": "Glitches per second:",
        "hiss": "Constant hiss:",
        "bursts": "Bursts:",
        "slant": "Slant:",
        "gloom": "Gloom:",
        "roughness": "Roughness:",
        "position": "Line at (%):",
        "towards": "Smear towards:",
        "sweep": "Sweep speed:",
        "angle": "Rock angle (°):",
        "fill": "Corners:",
        "nesting": "Copies inside:",
        "scale": "Each copy's size:",
        "copies": "Copies:",
        "delay": "Delay (s):",
        "fade": "Each copy fainter by:",
        "sensitivity": "Sensitivity:",
        "show": "Show:",
        "x": "Piece from - across (%):",
        "y": "Piece from - down (%):",
        "drift": "Drift:",
        "shuffle": "Shuffle number:",
        "turned": "Pieces turned round:",
        "length": "Trail length:",
        "frames": "Frames blended:",
        "rate": "Flashes per second:",
        "flash": "Flash:",
        "fps": "Frames per second:",
        "wear": "Wear:",
        "tracking": "Tracking trouble:",
        "ratio": "Shape:",
        "grade": "Colour grade:",
        "vignette": "Dark corners:",
        "bpm": "Beats per minute:",
        "area": "Shimmer:",
        "clear": "Clear middle:",
    },
)
CHOICES = Labels(
    "fxlab.choices",
    {
        "vintage": "Vintage",
        "cross_process": "Cross-processed",
        "color_negative": "Colour negative",
        "strong_contrast": "Strong contrast",
        "lighter": "Lighter",
        "darker": "Darker",
        "turbo": "Rainbow",
        "heat": "Heat",
        "magma": "Magma",
        "viridis": "Viridis",
        "cool": "Cool",
        "fiery": "Fiery",
        "white": "White",
        "faded": "The picture, faded",
        "colour": "In colour",
        "grey": "Grey",
        "keep": "Keep the picture's colours",
        "left": "Left half",
        "right": "Right half",
        "top": "Top half",
        "bottom": "Bottom half",
        "four": "Top-left quarter (four-way)",
        "circles": "Circles from the middle",
        "sideways": "Sideways",
        "black": "Black",
        "mirrored": "Mirrored",
        "repeated": "Repeated",
        "plain": "Plain",
        "turned": "Turned round",
        "own": "The picture's own",
        "one": "One colour",
        "flat": "Flat colours and outlines",
        "ink": "Outlines only",
        "bleach_bypass": "Bleach bypass",
        "lomo": "Lomo",
        "pink": "Colour (pink leaves)",
        "binoculars": "Binoculars",
        "show": "Show",
        "hide": "Hide",
        "warhol": "Warhol",
        "neon": "Neon",
        "pastel": "Pastel",
        "still": "Still",
        "wander": "Wandering",
        "shimmer": "Shimmering",
        "to_right": "Right",
        "to_left": "Left",
        "to_bottom": "Down",
        "to_top": "Up",
        "spin": "Spin round",
        "rock": "Rock side to side",
        "zoom": "Zoom in so none show",
        "over": "Over the picture",
        "moving": "Only what moves",
        "gameboy": "Handheld green",
        "cga": "CGA (cyan and magenta)",
        "amber": "Amber screen",
        "virtualboy": "Red screen",
        "r239": "Widescreen 2.39:1",
        "r200": "2:1",
        "r185": "1.85:1",
        "teal_orange": "Teal & orange",
        "warm": "Warm",
        "cold": "Cold",
        "natural": "Natural",
        "handheld": "Handheld sway",
        "earthquake": "Earthquake",
        "kick": "Punch on the beat",
        "smooth": "Smooth breathing",
        "from_bottom": "Strongest at the bottom",
        "everywhere": "Everywhere",
        "planet": "Little planet",
        "tunnel": "Tunnel",
    },
)
SHAPES = Labels(
    "fxlab.shapes",
    {
        "frame": "The whole picture",
        "ellipse": "Inside an ellipse",
        "rectangle": "Inside a rectangle",
        "ellipse_out": "Outside an ellipse",
        "rectangle_out": "Outside a rectangle",
    },
)
BLEND_LABELS = Labels(
    "fxlab.blends",
    {
        "normal": "Normal",
        "screen": "Screen (lighter)",
        "multiply": "Multiply (darker)",
        "overlay": "Overlay",
        "softlight": "Soft light",
        "hardlight": "Hard light",
        "difference": "Difference",
        "lighten": "Lighten",
        "darken": "Darken",
        "addition": "Add",
    },
)
GROUP_TITLES = Labels("fxlab.groups", {"stylize": "🎨 Stylize", "distort": "🌀 Distort & time"})
SECTION_TITLES = Labels(
    "fxlab.sections",
    {
        "colour": "Colour looks",
        "camera": "Cameras & screens",
        "art": "Art",
        "light": "Light & focus",
        "pattern": "Mirrors & patterns",
        "warp": "Warps & moves",
        "time": "Time",
        "glitch": "Glitch & weather",
    },
)


class Section(NamedTuple):
    """One row of SECTIONS: the page (fxlab group), the heading, its effects."""

    group: str
    name: str
    effects: tuple[str, ...]


#: the lists' sections, in order: (group, section, effects)
SECTIONS: tuple[Section, ...] = (
    Section(
        "stylize",
        "colour",
        (
            "noir",
            "sepia",
            "duotone",
            "film",
            "teal_orange",
            "cinema",
            "colour_splash",
            "infrared",
            "solarize",
            "negative",
            "thermal",
            "rainbow",
        ),
    ),
    Section(
        "stylize",
        "camera",
        ("old_film", "vhs", "crt", "night_vision", "security_cam", "hologram", "underwater"),
    ),
    Section(
        "stylize",
        "art",
        (
            "posterize",
            "cartoon",
            "sketch",
            "watercolour",
            "halftone",
            "pop_art",
            "neon",
            "emboss",
            "led",
            "pixelate",
            "retro",
        ),
    ),
    Section("stylize", "light", ("glow", "dreamy", "light_leak", "spotlight", "miniature")),
    Section(
        "distort",
        "pattern",
        (
            "kaleidoscope",
            "kaleido_tiles",
            "mirror",
            "tiles",
            "shuffle_tiles",
            "droste",
            "tiny_planet",
        ),
    ),
    Section(
        "distort",
        "warp",
        (
            "swirl",
            "ripple",
            "fisheye",
            "frosted",
            "heat_haze",
            "pixel_smear",
            "chromatic",
            "spin",
            "shake",
            "zoom_pulse",
            "zoom_blur",
            "speed_lines",
        ),
    ),
    Section(
        "distort",
        "time",
        ("trails", "ghost", "time_echo", "delay_grid", "motion_xray", "strobe", "step_print"),
    ),
    Section("distort", "glitch", ("glitch", "static", "rain", "snow")),
)

Setting = tk.DoubleVar | tk.StringVar | ColourButton


class EffectLab(tk.Frame):
    """The page for one group (core.ops.fxlab.GROUPS) inside *tab* (the Special
    Effects page, which does the rendering)."""

    def __init__(self, parent: tk.Misc, tab: BaseTab, group: str) -> None:
        super().__init__(parent, bg=CLR["bg"])
        self.tab = tab
        self.group = group
        self.effects = tuple(fl.BY_ID[e] for g, _sec, ids in SECTIONS if g == group for e in ids)
        self.rows: list[str | None] = []  # list row -> effect id (None: a heading)
        self.src_var = tk.StringVar()
        self.settings: dict[str, dict[str, Setting]] = {}  # effect id -> its settings
        self._size = (1920, 1080)
        self._preview_job: str | None = None
        self.effect = self.effects[0]
        self._build()
        self.choose(self.effect.id)

    # ── Building ─────────────────────────────────────────────────────────────

    def _build(self) -> None:
        left = tk.Frame(self, bg=CLR["bg"])
        left.pack(side="left", fill="y", padx=px(8, 4), pady=px(8))
        self.listbox = tk.Listbox(
            left, width=31, exportselection=False, activestyle="none", font=(UI_FONT, 10)
        )
        bar = linked_scrollbar(left, self.listbox)
        bar.pack(side="right", fill="y")
        self.listbox.pack(side="left", fill="y", expand=True)
        for group, section, ids in SECTIONS:
            if group != self.group:
                continue
            self.listbox.insert("end", SECTION_TITLES[section].upper())
            colour_row(
                self.listbox,
                "end",
                fg=CLR["fgdim"],
                selectbackground=CLR["bg"],
                selectforeground=CLR["fgdim"],
            )
            self.rows.append(None)
            for eid in ids:
                self.listbox.insert("end", "   " + NAMES[eid])
                self.rows.append(eid)
        self.listbox.bind("<<ListboxSelect>>", self._picked)

        right = tk.Frame(self, bg=CLR["bg"])
        right.pack(side="left", fill="both", expand=True)
        body = scroll_body(right)
        self.title = tk.Label(
            body, text="", font=(UI_FONT, 12, "bold"), bg=CLR["bg"], fg=CLR["accent"]
        )
        self.title.pack(anchor="w", padx=px(14), pady=px(10, 0))
        self.blurb = tk.Label(
            body, text="", bg=CLR["bg"], fg=CLR["fgdim"], justify="left", wraplength=px(560)
        )
        self.blurb.pack(anchor="w", padx=px(14))
        self.src_row = FileRow(
            body, t("common.source_video"), self.src_var, on_change=self._source_changed
        )
        self.src_row.pack(fill="x", padx=px(14), pady=px(8, 4))
        self.compare = CompareView(body, 320, 180)
        self.compare.pack(pady=px(4))
        self.params_box = tk.LabelFrame(body, text=f"  {t('section.options')}  ", padx=px(12))
        self.params_box.pack(fill="x", padx=px(14), pady=px(6))
        self._build_where(body)
        self.encoder, self.out_row = output_section(
            body,
            t("common.output_file"),
            ("h264", "hevc", "av1", "vp9", "prores"),
            suggest=lambda: self.tab.suggest_output(self.src_row.path, self.effect.id),
        )
        self.btn = self.tab.make_render_btn(
            body, t_or("fxlab.render", "✨  RENDER EFFECT"), self.render, width=24
        )
        self.btn.pack(pady=px(8))
        self.console = self.tab.make_console_block(body, height=5, bg=CLR["bg"])

    def _build_where(self, body: tk.Frame) -> None:
        box = tk.LabelFrame(body, text=f"  {t_or('fxlab.where', 'Where')}  ", padx=px(12))
        box.pack(fill="x", padx=px(14), pady=px(4))
        self.whole_var = tk.BooleanVar(value=True)
        tk.Radiobutton(
            box,
            text=t_or("fxlab.whole_video", "The whole video"),
            variable=self.whole_var,
            value=True,
        ).pack(anchor="w")
        row = tk.Frame(box)
        row.pack(anchor="w", pady=px(2, 6))
        tk.Radiobutton(
            row,
            text=t_or("fxlab.only_from", "Only from"),
            variable=self.whole_var,
            value=False,
        ).pack(side="left")
        self.from_var, self.to_var = tk.StringVar(value="0"), tk.StringVar()
        self.fade_var = tk.StringVar(value="0.5")
        for var, label in ((self.from_var, ""), (self.to_var, t_or("fxlab.to", "to"))):
            if label:
                tk.Label(row, text=label).pack(side="left", padx=px(4, 0))
            entry = tk.Entry(row, textvariable=var, width=8)
            entry.pack(side="left", padx=px(4, 0))
            entry.bind("<FocusIn>", lambda _e: self.whole_var.set(False))
            frame_button(row, var, lambda: self.src_row.path, seconds_text).pack(side="left")
        tk.Label(row, text=t_or("fxlab.fade_s", "fading in and out over (s):")).pack(
            side="left", padx=px(8, 4)
        )
        tk.Entry(row, textvariable=self.fade_var, width=5).pack(side="left")
        strength = tk.Frame(box)
        strength.pack(anchor="w", pady=px(0, 6))
        tk.Label(strength, text=t_or("fxlab.strength", "Effect strength (%):")).pack(side="left")
        self.mix_var = tk.DoubleVar(value=100.0)
        tk.Scale(
            strength,
            variable=self.mix_var,
            from_=0,
            to=100,
            resolution=1,
            orient="horizontal",
            length=px(200),
            command=lambda _v: self.schedule_preview(),
        ).pack(side="left", padx=px(6))
        tk.Label(strength, text=t_or("fxlab.blend", "Blend:")).pack(side="left", padx=px(12, 4))
        self.blend_var = tk.StringVar(value=BLEND_LABELS["normal"])
        blend = ttk.Combobox(
            strength,
            textvariable=self.blend_var,
            values=list(BLEND_LABELS.values()),
            state="readonly",
            width=18,
        )
        blend.pack(side="left")
        blend.bind("<<ComboboxSelected>>", lambda _e: self.schedule_preview())
        self._build_shape(box)

    def _build_shape(self, box: tk.LabelFrame) -> None:
        """The part of the picture the effect goes on: all of it, or inside or
        outside a soft-edged ellipse or rectangle."""
        row = tk.Frame(box)
        row.pack(anchor="w", pady=px(0, 4))
        tk.Label(row, text=t_or("fxlab.shape", "Shape:")).pack(side="left")
        self.shape_var = tk.StringVar(value=SHAPES["frame"])
        shape = ttk.Combobox(
            row,
            textvariable=self.shape_var,
            values=list(SHAPES.values()),
            state="readonly",
            width=24,
        )
        shape.pack(side="left", padx=px(6))
        shape.bind("<<ComboboxSelected>>", lambda _e: self._shape_changed())
        self.shape_box = tk.Frame(box)
        self.shape_vars: dict[str, tk.DoubleVar] = {}
        for i, (key, label, default) in enumerate(
            (
                ("cx", t_or("fxlab.params.cx", "Centre - across (%):"), 50.0),
                ("cy", t_or("fxlab.params.cy", "Centre - down (%):"), 50.0),
                ("w", t_or("fxlab.shape_width", "Width (%):"), 50.0),
                ("h", t_or("fxlab.shape_height", "Height (%):"), 50.0),
                ("feather", t_or("fxlab.shape_feather", "Soft edge (%):"), 20.0),
            )
        ):
            var = tk.DoubleVar(value=default)
            self.shape_vars[key] = var
            tk.Label(self.shape_box, text=label).grid(row=i // 2, column=(i % 2) * 2, sticky="w")
            tk.Scale(
                self.shape_box,
                variable=var,
                from_=0,
                to=100,
                resolution=1,
                orient="horizontal",
                length=px(150),
                command=lambda _v: self.schedule_preview(),
            ).grid(row=i // 2, column=(i % 2) * 2 + 1, padx=px(4, 12))

    def _shape_changed(self) -> None:
        if self.shape().whole:
            self.shape_box.pack_forget()
        else:
            self.shape_box.pack(anchor="w", pady=px(0, 6))
        self.schedule_preview()

    def shape(self) -> fl.Shape:
        code = SHAPES.code_of(self.shape_var.get(), "frame")
        if code == "frame":
            return fl.FRAME
        v = {k: float(var.get()) for k, var in self.shape_vars.items()}
        return fl.Shape(
            code.removesuffix("_out"),
            v["cx"],
            v["cy"],
            v["w"],
            v["h"],
            v["feather"],
            invert=code.endswith("_out"),
        )

    def blend(self) -> str:
        return BLEND_LABELS.code_of(self.blend_var.get(), "normal")

    def _build_params(self) -> None:
        for child in self.params_box.winfo_children():
            child.destroy()
        mine = self.settings.setdefault(self.effect.id, {})
        if not self.effect.params:
            tk.Label(
                self.params_box, text=t_or("fxlab.no_settings", "Nothing to set."), fg=CLR["fgdim"]
            ).grid(row=0, column=0, sticky="w", pady=px(4))
        for row, p in enumerate(self.effect.params):
            widget = self._param_widget(p, mine)
            self.tab.form_row(self.params_box, row, PARAMS[p.key], widget, label_width=28)

    def _param_widget(self, p: fl.Param, mine: dict[str, Setting]) -> tk.Widget:
        changed: Callable[..., None] = lambda *_a: self.schedule_preview()  # noqa: E731
        if p.kind == "colour":
            button = mine.get(p.key)
            colour = button.colour if isinstance(button, ColourButton) else str(p.default)
            new = ColourButton(self.params_box, colour, show_hex=True, width=10, on_change=changed)
            mine[p.key] = new
            return new
        if p.kind == "choice":
            var = mine.get(p.key)
            if not isinstance(var, tk.StringVar):
                var = tk.StringVar(value=CHOICES[str(p.default)])
                mine[p.key] = var
            box = ttk.Combobox(
                self.params_box,
                textvariable=var,
                values=[CHOICES[c] for c in p.choices],
                state="readonly",
                width=28,
            )
            box.bind("<<ComboboxSelected>>", changed)
            return box
        var = mine.get(p.key)
        if not isinstance(var, tk.DoubleVar):
            var = tk.DoubleVar(value=float(p.default))
            mine[p.key] = var
        return tk.Scale(
            self.params_box,
            variable=var,
            from_=p.lo,
            to=p.hi,
            resolution=p.step,
            orient="horizontal",
            length=px(240),
            command=changed,
        )

    # ── Behaviour ────────────────────────────────────────────────────────────

    def choose(self, effect_id: str) -> None:
        """Show effect *effect_id*'s page."""
        self.effect = fl.BY_ID[effect_id]
        i = self.rows.index(effect_id)
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(i)
        self.listbox.see(i)
        self.title.config(text=NAMES[effect_id])
        self.blurb.config(text=BLURBS[effect_id])
        self._build_params()
        self.schedule_preview()

    def toggle_play(self) -> None:
        self.compare.toggle_play()

    def next_effect(self, step: int = 1) -> None:
        """The next effect in the list (*step* -1: the one before)."""
        ids = [e for e in self.rows if e]
        i = ids.index(self.effect.id) if self.effect.id in ids else 0
        self.choose(ids[(i + step) % len(ids)])

    def previous_effect(self) -> None:
        self.next_effect(-1)

    def _picked(self, _event: object = None) -> None:
        rows = selected_rows(self.listbox)
        if not rows:
            return
        row = rows[0]
        # a heading: the first effect under it
        eid = self.rows[row] or next((e for e in self.rows[row:] if e), None)
        if eid is not None:
            self.choose(eid)

    def values(self) -> dict[str, float | str]:
        """The chosen effect's settings, as core.ops.fxlab takes them."""
        out: dict[str, float | str] = {}
        mine = self.settings.get(self.effect.id, {})
        for p in self.effect.params:
            s = mine.get(p.key)
            if isinstance(s, ColourButton):
                out[p.key] = s.colour
            elif isinstance(s, tk.DoubleVar):
                out[p.key] = float(s.get())
            elif isinstance(s, tk.StringVar):
                out[p.key] = CHOICES.code_of(s.get(), str(p.default))
        return out

    def set_value(self, key: str, value: float | str) -> None:
        """Set one of the chosen effect's settings (as the controls would)."""
        s = self.settings[self.effect.id][key]
        if isinstance(s, ColourButton):
            s.set(str(value))
        elif isinstance(s, tk.DoubleVar):
            s.set(float(value))
        else:
            s.set(CHOICES[str(value)])
        self.schedule_preview()

    def load(self, path: str) -> None:
        self.src_row.set(path)
        self.src_row.flush()

    def _source_changed(self, path: str) -> None:
        info = ff.try_probe(path)
        if info is not None and info.has_video:
            self._size = common.even_size(info)
        self.compare.load(path)
        self.schedule_preview()
        if not self.out_row.path:
            self.out_row.set(self.tab.suggest_output(path, self.effect.id))

    def schedule_preview(self) -> None:
        if self._preview_job is not None:
            self.after_cancel(self._preview_job)
        self._preview_job = self.after(200, self._update_preview)

    def _update_preview(self) -> None:
        self._preview_job = None
        if self.src_row.path:
            self.compare.set_filter(self.preview_chain())

    def preview_chain(self) -> str:
        """The effect alone (the preview always shows it, wherever it will go)."""
        return fl.chain(
            self.effect,
            self.values(),
            *self._size,
            mix=self.mix_var.get() / 100,
            shape=self.shape(),
            blend=self.blend(),
        )

    def window(self) -> fl.Window:
        """Where the effect goes, from the "Where" box (raises ValueError)."""
        if self.whole_var.get():
            return fl.Window()
        start = common.number(
            self.from_var.get().strip() or "0", t_or("fxlab.from", "From"), 0, 1e6
        )
        end_text = self.to_var.get().strip()
        end = common.number(end_text, t_or("fxlab.to", "to"), 0, 1e6) if end_text else None
        fade = common.number(self.fade_var.get().strip() or "0", t_or("fxlab.fade", "Fade"), 0, 60)
        if end is not None and end <= start:
            raise ValueError(
                t_or("fxlab.end_after_start", "The effect has to end after it starts.")
            )
        return fl.Window(start, end, fade)

    def render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self.tab, src)
        if info is None:
            return
        try:
            window = self.window()
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        chain = fl.chain(
            self.effect,
            self.values(),
            *common.even_size(info),
            window,
            self.mix_var.get() / 100,
            self.shape(),
            self.blend(),
        )
        out = common.output_for(self.tab, self.out_row, src, self.effect.id)
        if not out:
            return
        common.render(
            self.tab,
            RenderJob(
                src=src, info=info, out=out, chain=chain, name=f"Effect: {NAMES[self.effect.id]}"
            ),
            encoder=self.encoder,
            console=self.console,
            btn=self.btn,
        )
