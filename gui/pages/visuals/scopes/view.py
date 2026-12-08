"""gui/pages/visuals/scopes/view.py - the scope beside the picture: a Preview
whose scope is drawn for the size it has on screen (core.ops.scopes.view_chain),
so it fills its box at its own aspect and stays crisp."""

from __future__ import annotations

from PySide6.QtCore import Slot

from core.ops import scopes as sc
from gui.kit.preview import Preview


class ScopeView(Preview):
    def __init__(self, key: str = "waveform") -> None:
        super().__init__()
        self._key = key

    def set_scope(self, key: str) -> None:
        if key in sc.SCOPES:
            self._key = key
            self._redraw()

    @Slot(int, int)
    def setViewSize(self, width: int, height: int) -> None:
        super().setViewSize(width, height)
        self._redraw()

    def _redraw(self) -> None:
        size = self.size()
        self.set_filter(sc.view_chain(self._key, size.width(), size.height()))
