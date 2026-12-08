"""gui/pages/social/intro_maker/card.py - the Intro/Outro Maker's "Card" box: the
title and subtitle, font and size, animation and place, colours, the background,
the length and frame rate, the size made, fading, music and a logo."""

from __future__ import annotations

import colorsys
import random
from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal

from core import ass
from core.i18n import Choices, Labels, t, t_or
from core.ops import intro_card as ic
from core.ops.intro_card import Background, Card, card_script
from gui.kit import common
from gui.kit.page import FileBox
from gui.kit.var import BooleanVar, StringVar
from gui.kit.widgets import ColourBox, pick_other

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
FRAME_RATES = ("24", "25", "30", "50", "60")


def _hexed(h: float, s: float, v: float) -> str:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return f"#{int(r * 255):02X}{int(g * 255):02X}{int(b * 255):02X}"


class CardDesign(QObject):
    """The "Card" box (see the module's docstring); *changed* after any change,
    for the preview."""

    page_part = True
    bgChanged = Signal()

    def __init__(self, changed: Callable[[], object]) -> None:
        super().__init__()
        self._changed = changed
        self.title_var = StringVar(t_or("intro_maker.sample.my_channel", "My Channel"))
        self.sub_var = StringVar(
            t_or("intro_maker.sample.subscribe_for_more", "Subscribe for more")
        )
        self.font_var = StringVar("Montserrat")
        self.size_var = StringVar(SIZES.label("Medium"))
        self.anim_var = StringVar(ANIMATIONS["fade"])
        self.pos_var = StringVar(POSITIONS["centre"])
        self.text_btn = ColourBox("#FFFFFF", on_change=self._recolour)
        self.accent_btn = ColourBox("#FFB300", on_change=self._recolour)
        self.bg_var = StringVar(BACKGROUNDS["gradient"])
        self.grad_var = StringVar(GRADIENTS["diagonal"])
        self.c1_btn = ColourBox("#1E1E2E", on_change=self._recolour)
        self.c2_btn = ColourBox("#7C3AED", on_change=self._recolour)
        self.bg_row = FileBox(kind="visual", on_change=lambda _p: self._changed())
        self.dur_var = StringVar("5")
        self.fps_var = StringVar("30")
        self.res_var = StringVar(next(iter(RESOLUTIONS)))
        self.fade_var = BooleanVar(True)
        self.music_row = FileBox(kind="audio")
        self.logo_row = FileBox(kind="image", on_change=lambda _p: self._changed())
        self.logo_place_var = StringVar(LOGO_PLACES["text"])
        for var in (
            self.title_var,
            self.sub_var,
            self.font_var,
            self.size_var,
            self.anim_var,
            self.pos_var,
            self.grad_var,
            self.dur_var,
            self.fps_var,
            self.res_var,
            self.fade_var,
            self.logo_place_var,
        ):
            var.trace_add("write", lambda *_: self._changed())
        self.bg_var.trace_add("write", lambda *_: self.bg_changed())

    # what the QML shows ────────────────────────────────────────────────────
    def _g_vars(self) -> dict[str, QObject]:
        return {name: var for name, var in vars(self).items() if name.endswith("_var")}

    def _g_parts(self) -> dict[str, QObject]:
        return {
            name: part
            for name, part in vars(self).items()
            if name.endswith(("_btn", "_row")) and isinstance(part, QObject)
        }

    def _g_choices(self) -> dict[str, list[str]]:
        return {
            "fonts": ass.families(),
            "sizes": list(SIZES),
            "animations": list(ANIMATIONS.values()),
            "positions": list(POSITIONS.values()),
            "backgrounds": list(BACKGROUNDS.values()),
            "gradients": list(GRADIENTS.values()),
            "rates": list(FRAME_RATES),
            "resolutions": list(RESOLUTIONS),
            "logoPlaces": list(LOGO_PLACES.values()),
        }

    def _g_bg(self) -> str:
        return self.bg_kind()

    cardVars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    cardParts = Property("QVariantMap", _g_parts, constant=True)  # type: ignore[assignment]
    choices = Property("QVariantMap", _g_choices, constant=True)  # type: ignore[assignment]
    bgKind = Property(str, _g_bg, notify=bgChanged)  # type: ignore[assignment]

    # ────────────────────────────────────────────────────────────────────────
    def surprise(self) -> None:
        """A random animation, font and place, on a fresh gradient whose colours
        go together (dark enough for white text)."""
        hue = random.random()
        self.c1_btn.set(_hexed(hue, 0.65, 0.22))
        self.c2_btn.set(_hexed(hue + random.uniform(0.08, 0.35), 0.7, 0.55))
        self.accent_btn.set(_hexed(hue + 0.5, 0.75, 0.95))
        self.text_btn.set("#FFFFFF")
        self.bg_var.set(BACKGROUNDS["gradient"])
        self.anim_var.set(pick_other(list(ANIMATIONS.values()), self.anim_var.get()))
        self.pos_var.set(pick_other(list(POSITIONS.values()), self.pos_var.get()))
        self.font_var.set(pick_other(ass.families(), self.font_var.get()))
        self.bg_changed()

    def _recolour(self, _colour: str) -> None:
        self._changed()

    def bg_changed(self) -> None:
        """The background's kind changed: what can be set for it, and the preview."""
        self.bgChanged.emit()
        self._changed()

    def bg_kind(self) -> str:
        return BACKGROUNDS.code_of(self.bg_var.get(), "solid")

    def look(self, w: int, h: int) -> ic.CardLook:
        """How the *w* x *h* card is made: its background, fading, music and logo."""
        bg = Background(
            self.bg_kind(),
            self.c1_btn.colour,
            self.c2_btn.colour,
            GRADIENTS.code_of(self.grad_var.get(), "horizontal"),
            self.bg_row.path,
        )
        logo = None
        if self.logo_row.path:
            place = LOGO_PLACES.code_of(self.logo_place_var.get(), "text")
            logo = ic.logo_spot(self._card(), w, h, self.logo_row.path, place)
        return ic.CardLook(
            background=bg, fade=self.fade_var.get(), music=self.music_row.path, logo=logo
        )

    def length(self) -> float:
        """The card's length (ValueError, said to the person, when it can't be made)."""
        dur = common.number(self.dur_var.get(), t("intro_maker.length"), 0.5, 120)
        if not self.title_var.get().strip() and not self.sub_var.get().strip():
            raise ValueError("Enter a title or subtitle.")
        return dur

    def size(self) -> tuple[int, int]:
        return RESOLUTIONS.get(self.res_var.get(), (1920, 1080))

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
            animation=ANIMATIONS.code_of(self.anim_var.get(), "fade"),
            position=POSITIONS.code_of(self.pos_var.get(), "centre"),
        )
