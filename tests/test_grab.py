"""Modal windows: grabbing one the window manager hasn't shown yet used to
fail with "grab failed: window not viewable" (KDE)."""

from __future__ import annotations

import time
import tkinter as tk

import pytest

from tabs.kit.tktyped import grab_when_shown

pytestmark = pytest.mark.gui


def test_a_window_is_grabbed_once_it_is_shown(ui):
    window = tk.Toplevel(ui.app)
    real = window.grab_set
    refusals = [3]

    def grab() -> None:  # as KDE does until the window is on screen
        if refusals[0]:
            refusals[0] -= 1
            raise tk.TclError("grab failed: window not viewable")
        real()

    window.grab_set = grab  # type: ignore[method-assign]
    grab_when_shown(window)  # no error: it tries again shortly
    deadline = time.monotonic() + 3
    while window.grab_current() is None and time.monotonic() < deadline:
        ui.pump(0.05)
    assert refusals[0] == 0 and window.grab_current() is window
    window.grab_release()
    window.destroy()


def test_a_window_closed_before_it_was_shown_is_left_alone(ui):
    window = tk.Toplevel(ui.app)

    def refuse() -> None:
        raise tk.TclError("grab failed: window not viewable")

    window.grab_set = refuse  # type: ignore[method-assign]
    grab_when_shown(window)
    window.destroy()
    ui.pump(0.2)  # the retries find it gone and stop
