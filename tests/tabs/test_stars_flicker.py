"""The Mystical theme's falling stars: switched on while the app is open, the
star layer stays put while pages are built (it was moved over a thousand times
in three seconds, which made the stars flicker)."""

from __future__ import annotations

import pytest


@pytest.mark.gui
def test_the_star_layer_only_moves_with_the_window(ui):
    from tabs.kit import stars

    tab = ui.open("Settings")
    tab.skins._on_skin_select("Classic")
    ui.pump(0.3)
    tab.skins._on_skin_select("Mystical")
    ui.pump(0.5)
    field = stars.running()
    assert field is not None
    overlay = field._overlay
    if overlay is None:
        pytest.skip("stars drawn behind the window here (no X SHAPE)")
        return
    moves: list[tuple[object, ...]] = []
    real = overlay.geometry

    def geometry(*a: object) -> object:
        if a:
            moves.append(a)
        return real(*a)  # pyright: ignore[reportCallIssue, reportArgumentType]

    setattr(overlay, "geometry", geometry)  # noqa: B010 - watching the calls
    try:
        for name in ("Screen Recorder", "Timeline Editor", "Special Effects"):
            ui.open(name)
            ui.pump(0.5)
        assert len(moves) <= 2, f"the star layer moved {len(moves)} times"
    finally:
        tab.skins._on_skin_select("Classic")
        ui.pump(0.2)
