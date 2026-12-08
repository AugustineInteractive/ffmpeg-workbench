"""Settings: the Appearance section - the themes (each shown in its own colours),
the falling stars of the themes that have them (speed and how many), and the
custom theme's colours, each picked from a swatch or typed as #RRGGBB.

The theme itself changes in QML (``Skin.use(name)``: the whole window takes it
at once); this part keeps what is chosen and says so."""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import settings
from core.i18n import t, t_or
from core.settings import update
from core.settings_labels import THEME_BLURBS, THEME_NAMES, custom_sections, theme_code
from core.skins import CUSTOM_DEFAULTS, SKINS, get_skin, load_skin_name, save_custom_colour
from gui.kit.var import DoubleVar, IntVar, StringVar
from gui.kit.widgets import ColourBox, normal_colour
from gui.pages.system.settings.part import Part

#: what a theme's card draws itself with
_CARD_COLOURS = ("sb_bg", "sb_btn", "sb_hover", "content", "panel", "accent", "fg", "fgdim")


def speed_label(mult: float) -> str:
    if mult < 0.4:
        return t_or("settings.speed_very_slow", "Very slow")
    if mult < 0.75:
        return t_or("settings.speed_slow", "Slow")
    if mult < 1.35:
        return t_or("settings.speed_default", "Default")
    if mult < 2.2:
        return t_or("settings.speed_fast", "Fast")
    return t_or("settings.speed_very_fast", "Very fast")


class SkinsPart(Part):
    """The themes, the stars, and (``custom``) the custom theme's colours."""

    starsChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._skin_var = StringVar(load_skin_name())
        self._star_speed_var = DoubleVar(settings.STAR_SPEED.get())
        self._star_count_var = IntVar(settings.STAR_COUNT.get())
        self._star_speed_var.trace_add("write", lambda *_: self._speed_changed())
        self._star_count_var.trace_add("write", lambda *_: self._count_changed())
        self.custom = CustomSkin()

    # what the QML shows ─────────────────────────────────────────────────────
    def _g_themes(self) -> list[dict[str, object]]:
        out: list[dict[str, object]] = []
        for name, skin in SKINS.items():
            if name == "Custom":  # it has its own place, below
                continue
            code = theme_code(name)
            out.append(
                {
                    "name": name,
                    "title": THEME_NAMES.get(code, name),
                    "blurb": THEME_BLURBS.get(code, skin["desc"]),
                    "stars": bool(skin.get("stars")),
                    "c": {k: skin[k] for k in _CARD_COLOURS},
                }
            )
        return out

    def _g_custom(self) -> QObject:
        return self.custom

    def _g_speed(self) -> str:
        return speed_label(float(self._star_speed_var.get()))

    def _g_count(self) -> str:
        return t("advanced_settings.count_stars", count=self._star_count_var.get())

    themes = Property("QVariantList", _g_themes, constant=True)  # type: ignore[assignment]
    customPart = Property(QObject, _g_custom, constant=True)  # type: ignore[assignment]
    speedText = Property(str, _g_speed, notify=starsChanged)  # type: ignore[assignment]
    countText = Property(str, _g_count, notify=starsChanged)  # type: ignore[assignment]

    @Slot(str, result=bool)
    def hasStars(self, name: str) -> bool:
        return bool(get_skin(name).get("stars"))

    # choosing ───────────────────────────────────────────────────────────────
    @Slot(str)
    def select(self, name: str) -> None:
        """*name* is the theme now (QML shows it at once with ``Skin.use``)."""
        if name not in SKINS:
            return
        self._skin_var.set(name)
        settings.THEME.set(name)
        shown = THEME_NAMES.get(theme_code(name), name)
        self.say(t("advanced_settings.name_applied_live", name=shown), "ok")

    def _speed_changed(self) -> None:
        settings.STAR_SPEED.set(float(self._star_speed_var.get()))
        self.starsChanged.emit()

    def _count_changed(self) -> None:
        settings.STAR_COUNT.set(int(self._star_count_var.get()))
        self.starsChanged.emit()


class CustomSkin(Part):
    """Every colour of the custom theme: a swatch to pick it and a box to type it,
    saved as it changes (``changed`` then: QML shows it when Custom is on)."""

    colourChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        current = get_skin("Custom")
        self._colour_vars: dict[str, StringVar] = {}
        self._boxes: dict[str, ColourBox] = {}
        self._sections: list[dict[str, object]] = []
        for title, props in custom_sections():
            rows: list[dict[str, object]] = []
            for label, key in props:
                initial = current.get(key) or CUSTOM_DEFAULTS.get(key) or "#222222"
                assert isinstance(initial, str)
                self._colour_vars[key] = StringVar(initial)
                self._boxes[key] = ColourBox(initial, on_change=partial(self.picked, key))
                rows.append(
                    {
                        "key": key,
                        "label": label,
                        "box": self._boxes[key],
                        "hex": self._colour_vars[key],
                    }
                )
            self._sections.append({"title": title, "rows": rows})

    def _g_sections(self) -> list[dict[str, object]]:
        return self._sections

    sections = Property("QVariantList", _g_sections, constant=True)  # type: ignore[assignment]

    def colour(self, key: str) -> str:
        return self._colour_vars[key].get()

    def picked(self, key: str, colour: str) -> None:
        """A colour chosen with the swatch."""
        self._colour_vars[key].set(colour)
        self._save(key, colour)

    @Slot(str, result=bool)
    def typed(self, key: str) -> bool:
        """A colour typed in *key*'s box (ignored until it is one)."""
        try:
            colour = normal_colour(self._colour_vars[key].get())
        except ValueError:
            return False
        self._colour_vars[key].set(colour)
        self._boxes[key].set(colour)
        self._save(key, colour)
        return True

    def _save(self, key: str, colour: str) -> None:
        save_custom_colour(key, colour)
        self.say(t("advanced_settings.saved"), "ok")
        self.colourChanged.emit()

    @Slot()
    def resetDefaults(self) -> None:
        """Every colour back to the custom theme's starting ones."""
        changes: dict[str, object] = {}
        for key, val in CUSTOM_DEFAULTS.items():
            if isinstance(val, str) and val.startswith("#") and key in self._colour_vars:
                self._colour_vars[key].set(val)
                self._boxes[key].set(val)
                changes[f"custom_color_{key}"] = val
        update(changes)
        self.say(t("advanced_settings.reset_to_defaults_2"), "ok")
        self.colourChanged.emit()
