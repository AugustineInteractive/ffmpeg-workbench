""", and . step a frame on the open tool - also right after it was picked
from the sidebar's search, whose text box would otherwise keep the keys."""

from __future__ import annotations


def test_opening_a_tool_from_search_hands_it_the_keys(ui):
    app = ui.app
    ui.open("Home")
    app.sidebar.focus_search()
    ui.pump(0.2)
    if not app.sidebar.typing_in_search():  # no keyboard focus on this display
        return
    app.show_page("Quick Trimmer")
    ui.pump(0.2)
    assert not app.sidebar.typing_in_search()


def test_clicking_a_frame_control_takes_the_keys(ui):
    from tabs import framestep

    tab = ui.open("Quick Trimmer")
    ui.pump(0.2)
    mine = (r() for r in list(framestep._order))
    control = next((w for w in mine if w is not None and framestep._inside(w, tab)), None)
    assert control is not None  # the trimmer's position slider
    if not control.winfo_viewable():  # not drawn on this display: a click can't reach it
        return
    ui.app.sidebar.focus_search()
    ui.pump(0.2)
    if not ui.app.sidebar.typing_in_search():
        return
    control.event_generate("<ButtonPress-1>", x=2, y=2)
    ui.pump(0.2)
    assert not ui.app.sidebar.typing_in_search(), ui.app.focus_get()
    assert framestep.on_key(ui.app, None, 1) == "break"  # . stepped a frame, typed nothing


def test_a_box_on_the_tool_left_behind_keeps_no_keys(ui):
    """Switching tools hid the old page, but the keyboard focus stayed in its
    box: , and . then did nothing on the new tool (typed into a hidden field)."""
    import tkinter as tk
    from tkinter import ttk

    from tabs import framestep

    old = ui.open("Universal Downsizer")
    box = next(w for w in ui.find(old, (tk.Entry, ttk.Combobox)) if w.winfo_viewable())
    box.focus_force()
    ui.pump(0.2)
    tab = ui.open("Quick Trimmer")
    ui.pump(0.2)
    focus = ui.app.focus_get()
    assert focus is None or focus.winfo_viewable()
    mine = (r() for r in list(framestep._order))
    control = next((w for w in mine if w is not None and framestep._inside(w, tab)), None)
    if control is not None and control.winfo_viewable():
        framestep.touch(control)
        assert framestep.on_key(ui.app, None, 1) == "break"
