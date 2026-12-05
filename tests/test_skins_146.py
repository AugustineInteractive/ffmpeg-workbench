"""The Light and High Contrast skins: every colour a skin needs, text that can be
read on each background (WCAG AA, 4.5:1), and fixed white text on a bright
button made readable when such a skin is on."""

import tkinter as tk

import pytest

from core import skins


def _lum(hex_colour: str) -> float:
    r, g, b = (int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5))

    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _contrast(a: str, b: str) -> float:
    x, y = _lum(a), _lum(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


@pytest.mark.parametrize("name", sorted(skins.CHECK_CONTRAST))
def test_new_skins_read_well(name):
    s = skins.SKINS[name]
    assert set(skins.COLOUR_KEYS) <= set(s)
    pairs = [
        ("fg", "content"),
        ("fg", "panel"),
        ("fgdim", "content"),
        ("input_fg", "input_bg"),
        ("sb_btn", "sb_bg"),
        ("console_fg", "console_bg"),
        ("accent", "content"),
        ("red", "content"),
    ]
    for fg, bg in pairs:
        assert _contrast(s[fg], s[bg]) >= 4.5, (name, fg, bg, _contrast(s[fg], s[bg]))
    assert _contrast("#FFFFFF", s["green"]) >= 4.5  # the Render buttons: white on green


@pytest.mark.gui
def test_unreadable_text_is_made_readable(monkeypatch):
    from tabs.kit import theme

    root = tk.Tk()
    try:
        yellow = tk.Button(root, text="Go", bg="#FFE600", fg="white")
        plain = tk.Label(root, text="Hi", bg="#000000", fg="#FFFFFF")
        monkeypatch.setattr(theme, "load_skin_name", lambda: "Classic")
        assert theme.ensure_readable(root) == 0  # a dark skin: left as it was
        monkeypatch.setattr(theme, "load_skin_name", lambda: "High Contrast")
        assert theme.ensure_readable(root) >= 1
        assert str(yellow.cget("fg")).lower() == "#000000"
        assert str(plain.cget("fg")).lower() == "#ffffff"
    finally:
        root.destroy()
