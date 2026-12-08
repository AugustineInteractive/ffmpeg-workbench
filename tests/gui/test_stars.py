"""The Mystical skin's falling stars on the Qt window: shown only with a theme
that has them, as many as Settings says, falling, and never in the way of a click."""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.qt]


def _stars(qt):
    for item in qt.items(qt.root.contentItem()):
        if item.metaObject().className().startswith("Stars"):
            return item
    raise LookupError("no stars in the window")


def test_stars_fall_only_with_a_starry_theme(qt):
    from core import settings

    skin = qt.window.skin
    stars = _stars(qt)
    assert not stars.property("visible")  # Classic: none
    try:
        settings.STAR_COUNT.set(30)
        skin.refreshStars()
        skin.use("Mystical")
        qt.pump(0.3)
        assert stars.property("visible") and not stars.property("enabled")  # clicks go through
        drawn = [i for i in stars.childItems() if i.property("text")]
        assert len(drawn) == 30
        before = stars.property("clock")
        ys = [d.property("y") for d in drawn]
        qt.pump(0.6)
        assert stars.property("clock") > before
        assert [d.property("y") for d in drawn] != ys  # they move
        settings.STAR_COUNT.set(60)
        skin.refreshStars()
        qt.pump(0.1)
        assert len([i for i in stars.childItems() if i.property("text")]) == 60
    finally:
        settings.STAR_COUNT.set(55)
        skin.refreshStars()
        skin.use("Classic")
        qt.pump(0.1)
    assert not stars.property("visible")
    assert not [i for i in stars.childItems() if i.property("text")]
