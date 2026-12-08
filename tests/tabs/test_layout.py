"""Every page fits the window: no control hidden behind another one (the
Webcam Studio bug of 1.4.3), and no text cut off - in English, and in German,
whose words run long.  FFW_TEST_LANGUAGE starts the window in that language."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tkinter as tk
from tkinter import ttk

import pytest

from core import i18n

LANGUAGE = os.environ.get("FFW_TEST_LANGUAGE", "")


def _start_language() -> None:
    """The language the window starts in: "pseudo" is English with every
    translated text marked «like this», so text that isn't translated shows."""
    if LANGUAGE == "pseudo":
        i18n.load_language("en_US")
        i18n._state.strings = {k: f"«{v}»" for k, v in i18n._state.fallback.items()}  # pyright: ignore[reportPrivateUsage]
    else:
        i18n.load_language(LANGUAGE)


if LANGUAGE:  # before the window is built (the harness builds it once per run)
    i18n.init = _start_language

# measured in pixels with the fonts the Linux runs use (Windows' fonts differ)
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="laid out with Linux fonts")

CONTROLS = (tk.Button, tk.Entry, tk.Checkbutton, tk.Radiobutton, tk.Scale, ttk.Combobox, tk.Listbox)
TEXTY = (tk.Label, tk.Button, tk.Checkbutton, tk.Radiobutton, ttk.Label, ttk.Button)


def _inside(w: tk.Misc | None, top: tk.Misc) -> bool:
    while w is not None:
        if w is top:
            return True
        w = w.master
    return False


def _covered(ui, w: tk.Misc) -> str:
    """What covers *w*'s middle (\"\" when nothing does, or it isn't on screen)."""
    win = ui.app
    if not w.winfo_viewable() or w.winfo_width() < 4:
        return ""
    x = w.winfo_rootx() + w.winfo_width() // 2
    y = w.winfo_rooty() + w.winfo_height() // 2
    port = w.master  # scrolled out of its scroll area: not shown now, not covered
    while port is not None and not isinstance(port, tk.Canvas):
        port = port.master
    box = port or win
    if not (box.winfo_rootx() <= x <= box.winfo_rootx() + box.winfo_width()):
        return ""
    if not (box.winfo_rooty() <= y <= box.winfo_rooty() + box.winfo_height()):
        return ""
    hit = win.winfo_containing(x, y)
    return "" if hit is None or _inside(hit, w) else hit.winfo_class()


def _laid_out_in(w: tk.Misc) -> tk.Misc:
    """The widget *w* is packed or gridded into (its parent unless placed with ``in_=``)."""
    how = "pack" if w.winfo_manager() == "pack" else "grid"
    info = str(w.tk.call(how, "info", str(w))).split()
    holder = info[info.index("-in") + 1] if "-in" in info else ""
    parent = w.master if w.master is not None else w
    return w.nametowidget(holder) if holder else parent


def _squashed(w: tk.Misc) -> bool:
    """Given far less height than it needs, or none at all: a page taller than the
    window squeezes what it packed last (laid out, its box showing, yet unmapped)."""
    try:
        if w.winfo_ismapped():
            return w.winfo_height() < w.winfo_reqheight() * 0.6
        node: tk.Misc = w
        # up to the box that was pushed out: laid out, unmapped, inside something shown
        # (a notebook's other pages, a forgotten box or a scrolled canvas stop the walk)
        while node.master is not None and node.winfo_manager() in ("pack", "grid"):
            holder = _laid_out_in(node)  # where it is packed or gridded (in_= may differ)
            if holder.winfo_ismapped():
                return True
            node = holder
        return False
    except tk.TclError:
        return False


def _widths(tab: tk.Misc) -> str:
    """Where the width goes: the window, the page and its widest parts (for CI's log)."""
    parts = sorted(tab.winfo_children(), key=lambda c: -c.winfo_reqwidth())[:3]
    return f"window {tab.winfo_toplevel().winfo_width()}, page {tab.winfo_width()}; " + ", ".join(
        f"{c.winfo_class()} {c.winfo_reqwidth()}" for c in parts
    )


def _cut(w: tk.Misc) -> int:
    """How many pixels of *w*'s one-line text don't fit."""
    if not w.winfo_ismapped() or not str(w.cget("text")).strip():
        return 0
    if int(w.cget("wraplength") or 0) > 0:
        return 0
    return w.winfo_reqwidth() - w.winfo_width()


@pytest.mark.gui
def test_every_page_fits(ui):
    problems: list[str] = []
    for name in ui.page_names():
        tab = ui.open(name)
        ui.pump(0.2)
        tab.update_idletasks()  # a slow machine: the layout settled before it's measured
        for w in ui.find(tab, CONTROLS):
            try:
                under = _covered(ui, w)
            except (tk.TclError, KeyError):
                continue
            if under:
                problems.append(f"{name}: a {w.winfo_class()} is hidden under a {under}")
            if _squashed(w):
                problems.append(f"{name}: a {w.winfo_class()} is squashed to {w.winfo_height()} px")
        for w in ui.find(tab, TEXTY):
            try:
                short = _cut(w)
            except (tk.TclError, KeyError, ValueError):
                continue
            if short > 3:
                problems.append(f"{name}: '{str(w.cget('text'))[:40]}' is cut off ({short} px)")
        wide = tab.winfo_reqwidth() - tab.winfo_width()
        if wide > 3:
            problems.append(f"{name}: the page is {wide} px wider than the window ({_widths(tab)})")
    assert not problems, "\n".join(problems)


@pytest.mark.gui
@pytest.mark.skipif(bool(LANGUAGE), reason="already running in another language")
def test_every_page_fits_in_german():
    env = {**os.environ, "FFW_TEST_LANGUAGE": "de_DE"}
    here = f"{__file__}::test_every_page_fits"
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", here],
        capture_output=True,
        text=True,
        env=env,
        timeout=900,
        cwd=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    )
    assert r.returncode == 0, r.stdout[-3000:]


#: words a page shows as they are, in every language (a font's name)
SAME_IN_EVERY_LANGUAGE = {"Montserrat"}
_WORDS = re.compile(r"[A-Za-z]{3,}(?:\s+[A-Za-z]{2,})+|^[^A-Za-z]*[A-Z][a-z]{3,}[^A-Za-z]*$")


@pytest.mark.gui
@pytest.mark.skipif(LANGUAGE != "pseudo", reason="needs the window in the made-up language")
def test_every_visible_text_is_translated(ui):
    found: list[str] = []
    for name in ui.page_names():
        tab = ui.open(name)
        ui.pump(0.1)
        for w in ui.find(tab, (*TEXTY, tk.LabelFrame, tk.Menubutton)):
            try:
                text = str(w.cget("text")).strip()
            except tk.TclError:
                continue
            if "«" in text or text in SAME_IN_EVERY_LANGUAGE or not _WORDS.search(text):
                continue
            found.append(f"{name}: {text[:60]!r}")
    assert not found, "Shown in English whatever the language:\n" + "\n".join(sorted(set(found)))


@pytest.mark.gui
@pytest.mark.skipif(bool(LANGUAGE), reason="already running in another language")
def test_no_page_shows_untranslated_text():
    env = {**os.environ, "FFW_TEST_LANGUAGE": "pseudo"}
    here = f"{__file__}::test_every_visible_text_is_translated"
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", here],
        capture_output=True,
        text=True,
        env=env,
        timeout=900,
        cwd=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    )
    assert r.returncode == 0, r.stdout[-4000:]
