"""Webcam Studio: a click on the preview chooses the layer in front at that
spot (as in an image editor) - or, after "Choose the face", the face to
replace in the chosen layer."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from typing import TYPE_CHECKING

from core.i18n import t_or
from core.webcam import stack as st

if TYPE_CHECKING:
    from core.webcam.studio import Studio
    from tabs.social.webcam.shots import LivePreview


class PreviewClicks:
    """Clicks on *screen* (the live preview, drawn by *live*): *select(key)*
    chooses a layer, *face_at((x, y))* takes the face to replace (shares of
    the chosen layer); *picture_size()* is the video's size; *say(text)*
    shows what to do next."""

    def __init__(
        self,
        screen: tk.Canvas,
        stack: st.Stack,
        *,
        studio: Callable[[], Studio | None],
        live: Callable[[], LivePreview],
        picture_size: Callable[[], tuple[int, int]],
        act: tuple[Callable[[int], object], Callable[[tuple[float, float]], object]],
        say: Callable[[str], object],
    ) -> None:
        self._stack = stack
        self._studio = studio
        self._live = live
        self._picture_size = picture_size
        self._select, self._face_at = act
        self._say = say
        self.picking = False
        screen.bind("<Button-1>", self.clicked)

    def pick_face(self) -> None:
        """The next click is on the face to replace."""
        self.picking = True
        self._say(t_or("webcam.click_face", "Click the face to replace in the preview"))

    def _boxes(self) -> dict[int, st.Box]:
        studio = self._studio()
        return studio.boxes() if studio is not None else {}

    def clicked(self, e: tk.Event[tk.Misc]) -> None:
        x, y = self._live().to_picture(e.x, e.y, self._picture_size())
        if not self.picking:
            key = st.hit(self._stack, self._boxes(), x, y)
            if key is not None and key != self._stack.chosen:
                self._select(key)
            return
        self.picking = False
        chosen = self._stack.selected
        left, top, right, bottom = self._boxes().get(chosen.key) or st.estimated_box(chosen.look)
        tx = (x - left) / max(1e-6, right - left)
        ty = (y - top) / max(1e-6, bottom - top)
        self._face_at((min(1.0, max(0.0, tx)), min(1.0, max(0.0, ty))))
