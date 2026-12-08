"""Text Blurrer: the person's own logo or words on top of what was hidden."""

from __future__ import annotations

import os
from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal

from core import ui
from core.ops.region_blur import Cover
from gui.kit.page import FileBox
from gui.kit.var import BooleanVar, DoubleVar, StringVar


class CoverBox(QObject):
    """The "Cover" choice: off, a picture, or words, with their size and opacity;
    *refresh()* after any change.  ``allowed`` is False while the way chosen
    makes the video frame by frame (nothing can go on top then)."""

    page_part = True
    changed = Signal()

    def __init__(self, refresh: Callable[[], object]) -> None:
        super().__init__()
        self._refresh = refresh
        self._allowed = True
        self._typed_job: str | None = None
        self.cover_var = BooleanVar(False)
        self.cover_kind = StringVar("image")
        self.cover_image = FileBox(kind="image", on_change=lambda _p: self._refresh())
        self.cover_text_var = StringVar()
        self.cover_fill_var = DoubleVar(0.85)
        self.cover_alpha_var = DoubleVar(1.0)
        for var in (self.cover_var, self.cover_kind):
            var.trace_add("write", lambda *_: self.toggled())
        for var in (self.cover_fill_var, self.cover_alpha_var):
            var.trace_add("write", lambda *_: self._refresh())
        self.cover_text_var.trace_add("write", lambda *_: self._typed())

    def _g_allowed(self) -> bool:
        return self._allowed

    def _g_image(self) -> QObject:
        return self.cover_image

    def _g_vars(self) -> dict[str, QObject]:
        return {
            "on": self.cover_var,
            "kind": self.cover_kind,
            "text": self.cover_text_var,
            "fill": self.cover_fill_var,
            "alpha": self.cover_alpha_var,
        }

    allowed = Property(bool, _g_allowed, notify=changed)  # type: ignore[assignment]
    image = Property(QObject, _g_image, constant=True)  # type: ignore[assignment]
    settings = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]

    def allow(self, on: bool) -> None:
        """Covers can (or, for a removal made frame by frame, can't) be used."""
        if on != self._allowed:
            self._allowed = on
            self.changed.emit()
        if not on and self.cover_var.get():
            self.cover_var.set(False)

    def toggled(self) -> None:
        self.changed.emit()
        self._refresh()

    def _typed(self) -> None:
        if self._typed_job is not None:
            ui.after_cancel(self._typed_job)
        self._typed_job = ui.after(400, self._typed_done)

    def _typed_done(self) -> None:
        self._typed_job = None
        self._refresh()

    def cover(self) -> Cover:
        """What goes on top of the hidden boxes (nothing unless asked for)."""
        if not self.cover_var.get():
            return Cover()
        fill, alpha = float(self.cover_fill_var.get()), float(self.cover_alpha_var.get())
        if self.cover_kind.get() == "image":
            image = self.cover_image.path
            return Cover(image=image if os.path.isfile(image) else "", fill=fill, opacity=alpha)
        return Cover(text=self.cover_text_var.get(), fill=fill, opacity=alpha)
