"""gui/kit/frameview.py - ``FrameView``: draws a Preview's frames in QML.

A painted item, so it draws on every renderer Qt may fall back to (Qt's own
video output shows nothing with the software renderer); Qt's video output is
used only while a file plays with sound."""

from __future__ import annotations

import contextlib

from PySide6.QtCore import Property, QObject, QRectF, Qt, Signal
from PySide6.QtGui import QImage, QPainter
from PySide6.QtQuick import QQuickItem, QQuickPaintedItem


class FrameView(QQuickPaintedItem):
    """``FrameView { preview: page.parts.preview }`` - the frame on show, fitted."""

    previewChanged = Signal()

    def __init__(self, parent: QQuickItem | None = None) -> None:
        super().__init__(parent)
        self._preview: QObject | None = None
        self.setAntialiasing(True)
        self.setFillColor(Qt.GlobalColor.black)

    def _g_preview(self) -> QObject | None:
        return self._preview

    def _s_preview(self, preview: QObject | None) -> None:
        if preview is self._preview:
            return
        if self._preview is not None:
            with contextlib.suppress(RuntimeError, TypeError):
                self._preview.frameShown.disconnect(self._redraw)  # type: ignore[attr-defined]
        self._preview = preview
        if preview is not None and hasattr(preview, "frameShown"):
            preview.frameShown.connect(self._redraw)  # type: ignore[attr-defined]
        self.previewChanged.emit()
        self.update()

    preview = Property(QObject, _g_preview, _s_preview, notify=previewChanged)  # type: ignore[assignment]

    def _redraw(self, *_a: object) -> None:
        self.update()

    def paint(self, painter: QPainter) -> None:
        get = getattr(self._preview, "current_image", None)
        image = get() if callable(get) else None
        if not isinstance(image, QImage) or image.isNull():
            return
        w, h = self.width(), self.height()
        scale = min(w / max(1, image.width()), h / max(1, image.height()))
        dw, dh = image.width() * scale, image.height() * scale
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(QRectF((w - dw) / 2, (h - dh) / 2, dw, dh), image)
