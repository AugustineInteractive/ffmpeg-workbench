"""🎲 Surprise me: picks something at random on the page and shows it."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import pytest

from tabs.kit.effect_lab import EffectLab
from tabs.kit.tktyped import shown_name, shown_tab


@pytest.mark.gui
def test_special_effects_surprise_shows_a_different_effect_each_time(ui):
    tab = ui.open("Special Effects")
    seen: set[str] = set()
    before = None
    for _ in range(25):
        tab.surprise()
        ui.pump(0.05)
        page = shown_tab(tab.notebook)
        assert page is not None
        if isinstance(page, EffectLab):
            now = f"lab:{page.effect.id}"
            assert page.listbox.curselection()  # the list shows the pick
        else:
            inner = next(c for c in page.winfo_children() if isinstance(c, ttk.Notebook))
            now = f"{page}:{shown_name(inner)}"
        assert now != before
        seen.add(now)
        before = now
    assert len(seen) > 10  # spread over the page, not stuck on a few
    assert not ui.dialogs.errors()


@pytest.mark.gui
@pytest.mark.parametrize(
    "tool",
    [
        "Special Effects",
        "LUT Applicator",
        "Crossfader",
        "Voice Changer",
        "Animated Titles",
        "Slideshow Maker",
        "Intro/Outro Maker",
        "Karaoke Generator",
    ],
)
def test_every_surprise_button_changes_something(ui, tool):
    tab = ui.open(tool)
    button = next(b for b in ui.find(tab, tk.Button) if "Surprise" in str(b.cget("text")))
    for _ in range(3):  # every press changes something (three in a row may come back round)
        before = {name: str(value) for name, (_kind, value) in ui.variables(tab).items()}
        button.invoke()
        ui.pump(0.1)
        after = {name: str(value) for name, (_kind, value) in ui.variables(tab).items()}
        if tool != "Special Effects":  # that one changes the page shown, not a setting
            assert before != after
    assert not ui.dialogs.errors()
    assert not ui.callback_errors, ui.callback_errors
