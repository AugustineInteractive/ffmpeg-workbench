"""Every Qt page fits: in German (long words) and right-to-left, at a small window
size, no text is cut short and nothing runs past the page's right edge (the page
scrolls down, never sideways)."""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.qt]

#: (tool, objectName or text) allowed to be cut short, with why
ALLOWED: dict[str, set[str]] = {}


def _pages() -> list[str]:
    from gui import registry

    return sorted(t.value for t in registry.PAGES)


def _clipped(item, page) -> bool:
    """*item* is inside something that clips (it scrolls sideways there, on purpose)."""
    it = item.parentItem()
    while it is not None and it is not page:
        if it.property("clip") is True:
            return True
        it = it.parentItem()
    return False


def _problems(qt, key: str) -> list[str]:
    from PySide6.QtCore import QPointF

    page = qt.item(key)
    width = page.width()
    found: list[str] = []
    for it in qt.items(page):
        if not it.isVisible() or it.width() <= 0 or it.opacity() == 0:
            continue
        # ancestors hidden or clipped away (a closed pop-up, a scrolled-off row) don't count
        text = it.property("text")
        right = it.mapToItem(page, QPointF(it.width(), 0)).x()
        left = it.mapToItem(page, QPointF(0, 0)).x()
        if right > width + 1 and left < width and not _clipped(it, page):
            found.append(
                f"runs off the page ({right:.0f} > {width:.0f}): {type(it).__name__} {text!r}"
            )
        hint = it.objectName() == "placeholder" or it.metaObject().className().endswith(
            "PlaceholderText"
        )
        if isinstance(text, str) and text and it.property("truncated") is True and not hint:
            if text not in ALLOWED.get(key, set()) and it.objectName() not in ALLOWED.get(
                key, set()
            ):
                found.append(f"cut short: {text!r}")
    return found


@pytest.mark.parametrize("lang", ["de_DE", "ar_MSA"])
@pytest.mark.parametrize("tool", _pages())
def test_every_page_fits(qt, tool, lang):
    from core import i18n

    old = i18n.get_language()
    i18n.load_language(lang)
    qt.window.engine.retranslate()
    qt.forget(tool)  # made in that language, as after a restart
    qt.root.setWidth(980)
    qt.root.setHeight(700)
    try:
        qt.open(tool)
        qt.pump(0.3)
        problems = _problems(qt, tool)
    finally:
        i18n.load_language(old)
        qt.window.engine.retranslate()
        qt.forget(tool)
        qt.root.setWidth(1320)
        qt.root.setHeight(860)
        qt.pump(0.1)
    assert not problems, f"{tool} in {lang}:\n" + "\n".join(problems[:20])
