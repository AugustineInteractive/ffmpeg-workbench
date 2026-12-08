"""gui/bridge.py - what the QML sees of the app's look and language.

* :class:`Skin` - the colours of the chosen theme (core/skins.py) and the sizes
  every component shares.  QML: ``import WbCore`` then ``Skin.c.accent``.  When
  the theme changes, every colour bound to it changes at once.
* :class:`Strings` - Qt's ``qsTr("replacer.apply")`` answered from core.i18n,
  so every page's text comes from the same 39 language files as before, and a
  change of language redraws the text in place (``QQmlEngine.retranslate``).
* :class:`Icons` - ``image://icon/film?color=#E2E2E2``: a Lucide icon
  (gui/qml/icons, ISC licence), in a colour, at the size asked for.
"""

from __future__ import annotations

import os
import re
import unicodedata
from typing import Any

from PySide6.QtCore import Property, QByteArray, QObject, QSize, Qt, QTranslator, Signal, Slot
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtQuick import QQuickImageProvider
from PySide6.QtSvg import QSvgRenderer

from core import i18n, skins

ICONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qml", "icons")

#: a translation key: dotted lower-case words (anything else is Qt's own text)
_KEY = re.compile(r"^[a-z0-9_]+(\.[A-Za-z0-9_]+)+$")


def _mix(a: str, b: str, amount: float) -> str:
    """*a* moved *amount* (0..1) of the way to *b*."""
    ca, cb = QColor(a), QColor(b)
    r = ca.redF() + (cb.redF() - ca.redF()) * amount
    g = ca.greenF() + (cb.greenF() - ca.greenF()) * amount
    bl = ca.blueF() + (cb.blueF() - ca.blueF()) * amount
    return QColor.fromRgbF(r, g, bl).name()


def _light(colour: str) -> bool:
    return QColor(colour).lightnessF() > 0.55


def palette(skin: skins.Skin) -> dict[str, Any]:
    """The skin's colours, plus the in-between shades the components use."""
    c: dict[str, Any] = {k: skin[k] for k in skins.COLOUR_KEYS}
    light = _light(skin["content"])
    toward = "#000000" if light else "#FFFFFF"
    c.update(
        light=light,
        stars=bool(skin.get("stars", False)),
        # surfaces, from the window's own colour up
        window=skin["content"],
        card=skin["panel"],
        cardHover=_mix(skin["panel"], toward, 0.04),
        raised=_mix(skin["panel"], toward, 0.07),
        line=skin["border"],
        lineStrong=_mix(skin["border"], toward, 0.12),
        # text
        text=skin["fg"],
        textDim=skin["fgdim"],
        textOnAccent="#000000" if _light(skin["accent"]) else "#FFFFFF",
        # the accent and its states
        accentHover=_mix(skin["accent"], toward, 0.12),
        accentPress=_mix(skin["accent"], "#000000", 0.15),
        accentSoft=_mix(skin["panel"], skin["accent"], 0.18),
        focus=skin["accent"],
        ok=skin["green"],
        bad=skin["red"],
        warn=skin["orange"],
        okSoft=_mix(skin["panel"], skin["green"], 0.15),
        badSoft=_mix(skin["panel"], skin["red"], 0.15),
        warnSoft=_mix(skin["panel"], skin["orange"], 0.15),
        field=skin["input_bg"],
        fieldText=skin["input_fg"],
        sidebar=skin["sb_bg"],
        sidebarText=skin["sb_btn"],
        sidebarSection=skin["sb_cat"],
        sidebarHover=skin["sb_hover"],
        sidebarActive=skin["sb_active"],
        console=skin["console_bg"],
        consoleText=skin["console_fg"],
    )
    return c


class Skin(QObject):
    """The theme's colours (``c``), its name, and whether stars fall (and how many,
    how fast: ``starCount``, ``starSpeed``, the settings 1.4 kept)."""

    changed = Signal()
    starsChanged = Signal()

    def __init__(self, name: str | None = None) -> None:
        super().__init__()
        self._name = name or skins.load_skin_name()
        self._c = palette(skins.get_skin(self._name))

    def _get_c(self) -> dict[str, Any]:
        return self._c

    def _get_name(self) -> str:
        return self._name

    c = Property("QVariantMap", _get_c, notify=changed)  # type: ignore[assignment]
    name = Property(str, _get_name, notify=changed)  # type: ignore[assignment]

    @Slot(str)
    def use(self, name: str) -> None:
        """Show the theme *name* (and keep it for next time)."""
        skins.save_skin_name(name)
        self.reload(name)

    def reload(self, name: str | None = None) -> None:
        self._name = name or skins.load_skin_name()
        self._c = palette(skins.get_skin(self._name))
        self.changed.emit()

    @Slot(result="QStringList")
    def names(self) -> list[str]:
        return list(skins.SKINS)

    def _get_star_count(self) -> int:
        from core import settings

        return settings.STAR_COUNT.get()

    def _get_star_speed(self) -> float:
        from core import settings

        return settings.STAR_SPEED.get()

    starCount = Property(int, _get_star_count, notify=starsChanged)  # type: ignore[assignment]
    starSpeed = Property(float, _get_star_speed, notify=starsChanged)  # type: ignore[assignment]

    @Slot()
    def refreshStars(self) -> None:
        """The stars' settings changed (Settings > Appearance): show them so."""
        self.starsChanged.emit()


def tidy(text: str) -> str:
    """Text as the Qt window shows it: without the emoji the Tk window put before a
    label ("🎼  APPLY" -> "APPLY": the components draw real icons) or the colon
    after one ("Output File:" -> "Output File": the layout shows what it labels)."""
    i = 0
    while i < len(text) and (
        unicodedata.category(text[i]) in ("So", "Sk", "Sm", "Cf", "Mn")
        or text[i] in " \u00a0\ufe0f\u200d\u2139"  # (ℹ is a letter to Unicode)
    ):
        i += 1
    out = text[i:] if i < len(text) else text
    if out.endswith((":", "：")) and len(out) > 1 and not out.endswith("::"):
        out = out[:-1].rstrip()
    return out


class Strings(QTranslator):
    """``qsTr(key)`` in any QML file, answered by core.i18n.t (tidied)."""

    def translate(  # type: ignore[override]
        self, context: str, source: str, disambiguation: str | None = None, n: int = -1
    ) -> str | None:
        if not source or not _KEY.match(source):
            return None  # Qt's own words (an error, a dialog's "Cancel"): left as they are
        return tidy(i18n.t(source))

    def isEmpty(self) -> bool:
        return False


class Language(QObject):
    """The language, for QML: right-to-left or not, and a switch."""

    changed = Signal()

    def __init__(self, on_change: Any = None) -> None:
        super().__init__()
        self._on_change = on_change

    def _rtl(self) -> bool:
        return i18n.is_rtl()

    def _code(self) -> str:
        return i18n.get_language()

    rtl = Property(bool, _rtl, notify=changed)  # type: ignore[assignment]
    code = Property(str, _code, notify=changed)  # type: ignore[assignment]

    @Slot(str, result=str)
    def t(self, key: str) -> str:
        """For text made in JavaScript (``qsTr`` needs a literal)."""
        return tidy(i18n.t(key))

    @Slot(str)
    def use(self, code: str) -> None:
        i18n.set_language(code)
        self.changed.emit()
        if self._on_change is not None:
            self._on_change()


class Icons(QQuickImageProvider):
    """``image://icon/<name>?color=<#rrggbb>`` - a Lucide icon drawn in a colour."""

    def __init__(self) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._svg: dict[str, bytes] = {}

    def _source(self, name: str) -> bytes:
        data = self._svg.get(name)
        if data is None:
            path = os.path.join(ICONS, os.path.basename(name) + ".svg")
            try:
                with open(path, "rb") as f:
                    data = f.read()
            except OSError:
                with open(os.path.join(ICONS, "circle-help.svg"), "rb") as f:
                    data = f.read()
            self._svg[name] = data
        return data

    def requestImage(self, id: str, size: QSize, requested: QSize) -> QImage:
        name, _, query = id.partition("?")
        colour = "#FFFFFF"
        stroke = ""
        for part in query.split("&"):
            key, _, value = part.partition("=")
            if key == "color" and value:
                colour = value
            elif key == "stroke" and value:
                stroke = value
        svg = self._source(name).replace(b"currentColor", colour.encode())
        if stroke:
            svg = svg.replace(b'stroke-width="2"', f'stroke-width="{stroke}"'.encode())
        w = requested.width() if requested.width() > 0 else 24
        h = requested.height() if requested.height() > 0 else w
        image = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        renderer = QSvgRenderer(QByteArray(svg))
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter)
        painter.end()
        if size is not None:
            size.setWidth(w)
            size.setHeight(h)
        return image
