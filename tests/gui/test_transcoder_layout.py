"""The Transcoder pages fit a small window (960×700): nothing sticks out to the right."""

from __future__ import annotations

import sys

import pytest

pytestmark = [
    pytest.mark.qt,
    pytest.mark.skipif(
        sys.platform == "win32",
        reason="Qt's offscreen platform has no fonts on Windows (test_layout.py checks every page there)",
    ),
]

TOOLS = [
    "downsizer", "proxy", "codec", "converter", "hdr", "tracks", "scaler", "fps_interpolator",
    "media_inspector", "metadata_cleaner", "compare", "encode_queue", "presets", "batch", "watch_folder",
]  # fmt: skip


def _clipped(it, page) -> bool:
    """*it* is inside something that cuts off what sticks out (a list, a scroll view)."""
    p = it.parentItem()
    while p is not None and p != page:
        if p.property("clip") and p.width() < page.width() - 40:  # not the page's own scroller
            return True
        p = p.parentItem()
    return False


def _too_wide(qt, key: str) -> list[str]:
    from PySide6.QtCore import QPointF

    page = qt.item(key)
    right = page.width() + 1
    out: list[str] = []
    for it in qt.items(page):
        if not it.isVisible() or it.width() <= 0 or _clipped(it, page):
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
        try:  # layouts settle over a few frames (slower on a busy machine)
            qt.wait_for(lambda: not _too_wide(qt, key), 5)
        except TimeoutError:
            pass
        assert not _too_wide(qt, key)[:5]
    finally:
        qt.root.setWidth(1320)
        qt.root.setHeight(860)
