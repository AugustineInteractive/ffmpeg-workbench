"""
tabs/kit/tktyped.py  -  The Tk calls whose type stubs are incomplete

Tk's type stubs leave a few methods untyped (``yview`` / ``xview``,
``curselection``, ``lift``, ``wm_attributes``), so using them makes a page
"partially unknown" to the type checker.  They are wrapped here, once, with
real types; pages call these instead.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import Literal, cast


def linked_scrollbar(
    parent: tk.Misc,
    view: tk.XView | tk.YView,
    orient: Literal["vertical", "horizontal"] = "vertical",
) -> ttk.Scrollbar:
    """A scrollbar in *parent* that scrolls *view* and follows it; the caller packs it."""
    bar = ttk.Scrollbar(parent, orient=orient)
    if orient == "vertical":
        assert isinstance(view, tk.YView)
        bar.configure(command=view.yview)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType] - stub gap
        view.configure(yscrollcommand=bar.set)  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType] - every YView widget has it
    else:
        assert isinstance(view, tk.XView)
        bar.configure(command=view.xview)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType] - stub gap
        view.configure(xscrollcommand=bar.set)  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType] - every XView widget has it
    return bar


def selected_rows(listbox: tk.Listbox) -> tuple[int, ...]:
    """The indices of *listbox*'s selected rows (typed: the stubs leave curselection untyped)."""
    return tuple(int(i) for i in listbox.curselection())  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType, reportUnknownArgumentType] - stub gap


def view_top(view: tk.YView) -> float:
    """How far down *view* is scrolled: the share of its content above the top (0..1)."""
    return float(view.yview()[0])  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType, reportIndexIssue] - stub gap


def raise_above(widget: tk.Misc, other: tk.Misc) -> None:
    """Stack *widget* above *other* (so a widget packed into *other* shows)."""
    widget.lift(other)  # pyright: ignore[reportUnknownMemberType] - stub gap


def tool_window(window: tk.Toplevel) -> None:
    """Keep a small helper window (a tooltip) off the Windows taskbar."""
    window.wm_attributes("-toolwindow", True)  # pyright: ignore[reportUnknownMemberType] - stub gap


def set_scale(scale: tk.Scale | ttk.Scale, value: float) -> None:
    """Move a slider (``tk.Scale.set`` is untyped in the stubs)."""
    scale.set(value)  # pyright: ignore[reportUnknownMemberType] - stub gap


def draw_image(
    canvas: tk.Canvas,
    x: float,
    y: float,
    image: tk.PhotoImage,
    anchor: Literal["center", "nw", "se"] = "center",
    tags: str = "",
) -> int:
    """Put *image* on *canvas* at (*x*, *y*); returns the item id."""
    return canvas.create_image(x, y, image=image, anchor=anchor, tags=tags)  # pyright: ignore[reportUnknownMemberType] - stub gap


def on_write(var: tk.Variable, callback: Callable[[], object]) -> str:
    """Call *callback()* whenever *var* changes (Tk's trace passes three
    untyped names nobody uses); returns the trace id."""

    def fire(*_: object) -> None:
        callback()

    return var.trace_add("write", fire)


def add_pane(paned: tk.PanedWindow, child: tk.Widget, minsize: int) -> None:
    """Add *child* to *paned*, never narrower than *minsize*."""
    paned.add(child, minsize=minsize)  # pyright: ignore[reportUnknownMemberType] - stub gap


def current_tab(notebook: ttk.Notebook) -> int:
    """The index of *notebook*'s shown tab."""
    return int(notebook.index(notebook.select()))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType] - stub gap


def shown_tab(notebook: ttk.Notebook) -> tk.Misc | None:
    """The page *notebook* shows (None when it has none)."""
    name = str(notebook.select())  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType] - stub gap
    return notebook.nametowidget(name) if name else None


def tab_names(notebook: ttk.Notebook) -> list[str]:
    """The Tk names of *notebook*'s pages, in order."""
    return [str(n) for n in notebook.tabs()]  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType, reportUnknownArgumentType] - stub gap


def shown_name(notebook: ttk.Notebook) -> str:
    """The Tk name of the page *notebook* shows ("" when none)."""
    return str(notebook.select())  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType] - stub gap


def show_tab(notebook: ttk.Notebook, name: str) -> None:
    """Show *notebook*'s page called *name* (a Tk name from :func:`tab_names`)."""
    notebook.select(name)  # pyright: ignore[reportUnknownMemberType] - stub gap


def set_enabled(on: bool, *widgets: tk.Misc) -> None:
    """Grey out *widgets* (or bring them back) when they don't apply: a frame's
    contents go with it, and a ttk widget keeps its read-only flag."""
    for w in widgets:
        if isinstance(w, ttk.Widget):
            w.state(["!disabled"] if on else ["disabled"])  # pyright: ignore[reportUnknownMemberType] - stub gap
        elif isinstance(w, (tk.Frame, tk.LabelFrame, tk.Toplevel)):
            set_enabled(on, *w.winfo_children())
        elif isinstance(w, tk.Widget):
            options = w.keys()  # a Tk widget can't be asked "in" directly
            if "state" in options:
                w.configure({"state": "normal" if on else "disabled"})
        if isinstance(w, ttk.Frame | ttk.LabelFrame):
            set_enabled(on, *w.winfo_children())


def hide_tab(notebook: ttk.Notebook, page: tk.Misc) -> None:
    """Take *page* off *notebook*'s tabs; ``notebook.add(page)`` puts it back in its place."""
    notebook.hide(page)  # pyright: ignore[reportUnknownMemberType] - stub gap


def overlay(window: tk.Toplevel, alpha: float) -> None:
    """Make *window* a see-through layer over the whole screen, on top of everything."""
    window.attributes("-alpha", alpha, "-fullscreen", True, "-topmost", True)  # pyright: ignore[reportUnknownMemberType] - stub gap


def row_text(listbox: tk.Listbox, index: int) -> str:
    """The text of row *index* of *listbox*."""
    return str(listbox.get(index))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType] - stub gap


def nearest_row(listbox: tk.Listbox, y: int) -> int:
    """The row of *listbox* nearest to *y* (in its own pixels)."""
    return int(listbox.nearest(y))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType] - stub gap


def raw_value(widget: tk.Misc, var: tk.Variable) -> object:
    """*var*'s value as Tcl holds it (no conversion, so an empty number box
    reads "" instead of raising)."""
    return cast("object", widget.getvar(str(var)))  # pyright: ignore[reportUnknownMemberType] - stub gap


def colour_row(listbox: tk.Listbox, index: int | str, **colours: str) -> None:
    """Colour one row of *listbox* (fg, bg, selectforeground, selectbackground)."""
    listbox.itemconfig(index, **colours)  # pyright: ignore[reportUnknownMemberType] - stub gap


def grab_when_shown(window: tk.Toplevel, tries: int = 50) -> None:
    """Make *window* modal once the window manager has shown it.  Grabbing a
    new window straight away fails on some desktops (KDE among them) with
    "grab failed: window not viewable", so this tries again every 20 ms for
    about a second, without blocking.  A window that can't be grabbed still
    works, just not modally."""
    try:
        window.grab_set()
    except tk.TclError:
        try:
            alive = bool(window.winfo_exists())
        except tk.TclError:
            return
        if tries > 0 and alive:
            window.after(20, _grab_again(window, tries - 1))


def _grab_again(window: tk.Toplevel, tries: int) -> Callable[[], None]:
    def again() -> None:
        grab_when_shown(window, tries)

    return again


def lower_widget(widget: tk.Misc) -> None:
    """Put *widget* under its siblings (Misc.lower, not Canvas.lower, which moves items)."""
    tk.Misc.lower(widget)  # pyright: ignore[reportUnknownMemberType] - Misc.lower's stub is untyped


def lift_above(window: tk.Misc, other: tk.Misc) -> None:
    """Raise *window* just above *other*."""
    window.lift(other)  # pyright: ignore[reportUnknownMemberType] - lift's stub is untyped


def add_option(
    app: tk.Misc,
    pattern: str,
    value: object,
    priority: Literal[
        "widgetDefault", "startupFile", "userDefault", "interactive"
    ] = "widgetDefault",
) -> None:
    """One option-database default for the widgets made from now on."""
    app.option_add(pattern, value, priority)  # pyright: ignore[reportUnknownMemberType] - stub gap


def fullscreen(window: tk.Toplevel) -> None:
    """Make *window* cover the whole screen."""
    window.attributes("-fullscreen", True)  # pyright: ignore[reportUnknownMemberType] - stub gap


def make_transient(window: tk.Toplevel, owner: tk.Misc) -> None:
    """Keep *window* above *owner*'s window (and minimised with it)."""
    window.transient(owner.winfo_toplevel())  # pyright: ignore[reportArgumentType] - Tk or Toplevel: both are windows


def split_list(widget: tk.Misc, data: str) -> list[str]:
    """A Tcl list (a drop's file names, braces round names with spaces) as strings."""
    return [str(p) for p in widget.tk.splitlist(data)]  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType] - stub gap


def combo_values(combo: ttk.Combobox) -> list[str]:
    """*combo*'s choices, as text."""
    return [str(v) for v in combo.cget("values")]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType] - stub gap
