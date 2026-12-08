"""The Transcoder pages fit a small window (960×700): nothing sticks out to the right."""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.qt]

TOOLS = ["downsizer", "proxy", "codec", "converter", "hdr"]


def _too_wide(qt, key: str) -> list[str]:
    from PySide6.QtCore import QPointF

    page = qt.item(key)
    right = page.width() + 1
    out: list[str] = []
    for it in qt.items(page):
        if not it.isVisible() or it.width() <= 0 or it.property("clip"):
            continue
        x = it.mapToItem(page, QPointF(0, 0)).x()
        if x + it.width() > right:
            out.append(
                f"{it.metaObject().className()} {it.property('text')!r} ends at {x + it.width():.0f}"
            )
    return out


@pytest.mark.parametrize("key", TOOLS)
def test_the_page_fits_a_small_window(qt, key):
    qt.root.setWidth(960)
    qt.root.setHeight(700)
    try:
        qt.open(key)
        qt.pump(0.3)
        assert not _too_wide(qt, key)[:5]
    finally:
        qt.root.setWidth(1320)
        qt.root.setHeight(860)
