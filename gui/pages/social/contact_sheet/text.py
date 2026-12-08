"""The Contact Sheet's "Text" box: which details the header shows, a title,
where the times go and the tile numbers, the font, its size and colour."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Property, QObject

from core import ass
from core.i18n import Labels, t
from core.ops import contact_sheet as cs
from gui.kit import common
from gui.kit.var import BooleanVar, StringVar
from gui.kit.widgets import ChoiceBox, ColourBox

CORNERS = Labels(
    "contact_sheet.corners",
    {
        cs.Corner.BOTTOM_RIGHT: "Bottom right",
        cs.Corner.BOTTOM_LEFT: "Bottom left",
        cs.Corner.TOP_RIGHT: "Top right",
        cs.Corner.TOP_LEFT: "Top left",
        cs.Corner.OFF: "Off",
    },
)
DETAILS = Labels(
    "contact_sheet.details",
    {
        cs.Detail.NAME: "File name",
        cs.Detail.SIZE: "File size",
        cs.Detail.DURATION: "Duration",
        cs.Detail.RESOLUTION: "Resolution",
        cs.Detail.FPS: "Frame rate",
        cs.Detail.BITRATE: "Bit rate",
        cs.Detail.VIDEO: "Video codec",
        cs.Detail.AUDIO: "Audio",
        cs.Detail.CONTAINER: "Container",
    },
)


class TextBox(QObject):
    """The "Text" box (*changed* after any change).  QML: ``page.parts.text``."""

    page_part = True

    def __init__(self, changed: Callable[..., object]) -> None:
        super().__init__()
        self._changed = changed
        self.detail_vars: dict[cs.Detail, BooleanVar] = {}
        for detail in DETAILS:
            var = BooleanVar(detail in cs.DEFAULT_DETAILS)
            var.trace_add("write", self._changed)
            self.detail_vars[detail] = var
        self.title_var = StringVar()
        self.corner = ChoiceBox(CORNERS, cs.Corner.BOTTOM_RIGHT, on_change=self._changed)
        self.numbers_var = BooleanVar(False)
        self.font_var = StringVar("Montserrat")
        self.text_size_var = StringVar("0")
        self.text_btn = ColourBox("#FFFFFF", on_change=lambda _c: self._changed())
        for v in (self.title_var, self.numbers_var, self.font_var, self.text_size_var):
            v.trace_add("write", self._changed)

    def labels(self) -> cs.Labels:
        """What the sheet says, as set.  ValueError (a sentence) when a box is wrong."""
        return cs.Labels(
            details=frozenset(d for d, var in self.detail_vars.items() if var.get()),
            title=self.title_var.get(),
            timestamps=self.corner.value,
            numbers=self.numbers_var.get(),
            font=self.font_var.get(),
            text_size=int(
                common.number(self.text_size_var.get() or "0", t("contact_sheet.text_size"), 0, 120)
            ),
            text_colour=self.text_btn.colour,
        )

    # QML ─────────────────────────────────────────────────────────────────────
    def _g_details(self) -> list[dict[str, Any]]:
        return [{"text": DETAILS[d], "var": var} for d, var in self.detail_vars.items()]

    def _g_vars(self) -> dict[str, QObject]:
        return {
            "title": self.title_var,
            "numbers": self.numbers_var,
            "font": self.font_var,
            "size": self.text_size_var,
        }

    def _g_corner(self) -> QObject:
        return self.corner

    def _g_colour(self) -> QObject:
        return self.text_btn

    def _g_fonts(self) -> list[str]:
        return ass.families()

    details = Property("QVariantList", _g_details, constant=True)  # type: ignore[assignment]
    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    cornerBox = Property(QObject, _g_corner, constant=True)  # type: ignore[assignment]
    colour = Property(QObject, _g_colour, constant=True)  # type: ignore[assignment]
    fonts = Property("QVariantList", _g_fonts, constant=True)  # type: ignore[assignment]
