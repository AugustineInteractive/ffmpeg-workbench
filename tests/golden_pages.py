"""Snapshots of every page, for refactoring without changing anything a person sees
or gets: the widget tree (what is shown, in what order, laid out how), the settings
a Builder recipe saves (their names and starting values), and - for the tools the
Builder can host - the exact FFmpeg command a sample video gets.

Record before a refactor (``GOLDEN_UPDATE=1 pytest tests/test_page_golden.py``), then
run it again after with ``GOLDEN=1``: every page must come out the same.  The snapshots are kept
in ``.cache/golden-pages`` (they depend on this machine); with none recorded it skips.
"""

from __future__ import annotations

import json
import os
import re
import tkinter as tk
from tkinter import ttk
from typing import Any

# kept with the tests (and checked by CI): what a page shows must not change
# unless the change is meant - then GOLDEN_UPDATE=1 records it again
GOLDEN_DIR = os.environ.get("GOLDEN_DIR") or os.path.join(os.path.dirname(__file__), "golden")

#: options that describe what a widget shows or how it behaves - recorded when a
#: page sets them (a value Tk itself starts with differs between Tk versions)
_OPTIONS = (
    "text", "label", "state", "orient", "from", "to", "resolution", "width", "show",
    "height", "length", "value", "onvalue", "offvalue", "values", "increment",
    "tickinterval", "showvalue", "sliderlength", "digits", "bigincrement", "mode",
    "maximum", "selectmode", "exportselection", "takefocus", "indicatoron",
    "background", "foreground", "font", "relief", "overrelief", "borderwidth", "cursor",
    "wraplength", "justify", "anchor", "padx", "pady", "compound", "labelanchor",
    "selectcolor", "activebackground", "activeforeground", "disabledforeground",
    "highlightthickness", "highlightbackground", "highlightcolor", "insertbackground",
    "selectbackground", "selectforeground", "troughcolor", "sashwidth", "sashrelief",
    "style", "padding", "columns", "displaycolumns", "wrap", "spacing1", "spacing3",
)  # fmt: skip
#: options whose value is a Tk name: recorded as whether there is one, or (for the
#: settings a widget shows) which of the page's settings it is
_HAS = ("command", "postcommand", "validatecommand", "xscrollcommand", "yscrollcommand", "image")
_VARS = ("variable", "textvariable", "listvariable")
#: geometry options that decide the layout
_PACK = ("side", "fill", "expand", "anchor", "padx", "pady", "ipadx", "ipady")
_GRID = ("row", "column", "columnspan", "rowspan", "sticky", "padx", "pady", "ipadx", "ipady")
_PLACE = ("x", "y", "relx", "rely", "width", "height", "relwidth", "relheight", "anchor")


_STYLE_ID = re.compile(r"\b([A-Za-z]+)\d{6,}\.")
_SIZE = re.compile(r"\d+(?:[.,]\d+)?\s?(?:[KMGT]i?B|kB|bytes)\b")


def _plain(value: Any) -> Any:
    if isinstance(value, str):  # how much the app's folders hold changes run to run
        value = normalise_command([_SIZE.sub("<size>", value)], {})[0]
        value = _STYLE_ID.sub(r"\1#.", value)  # a style made per widget, named by its id
        for real, name in _FONTS.items():
            value = value.replace(real, name)
        return value
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, (tuple, list)):
        return [_plain(v) for v in value]
    return _plain(str(value))


def _fonts() -> dict[str, str]:
    from tabs.base_tab import MONO_FONT, UI_FONT  # this machine's choice of family

    return {
        f"{{{UI_FONT}}}": "<ui>",
        f"{{{MONO_FONT}}}": "<mono>",
        UI_FONT: "<ui>",
        MONO_FONT: "<mono>",
    }


_FONTS: dict[str, str] = {}


class _Names:
    """The page's Tk variables by the order they're first met (Tk's own names,
    PY_VAR12, depend on what else the app made)."""

    def __init__(self) -> None:
        self.seen: dict[str, str] = {}

    def __call__(self, w: tk.Misc, name: str) -> Any:
        if not name:
            return None
        key = self.seen.setdefault(name, f"var{len(self.seen)}")
        try:
            return [key, _plain(w.getvar(name))]
        except tk.TclError:
            return [key, "<unset>"]


def _changed(w: tk.Misc, name: str) -> tuple[bool, Any]:
    """(set by the page, its value) for option *name*."""
    try:
        spec = w.configure(name)  # (name, db name, db class, default, current)
        value = w.cget(name)
    except (tk.TclError, ValueError, TypeError):
        return False, None
    if not isinstance(spec, tuple) or len(spec) < 5:
        return True, value
    return str(spec[3]) != str(spec[4]), value


def _geometry(w: tk.Misc) -> dict[str, Any]:
    manager = w.winfo_manager()
    if manager == "pack":
        info = w.pack_info()  # type: ignore[attr-defined]
        return {"pack": {k: str(info.get(k)) for k in _PACK if k in info}}
    if manager == "grid":
        info = w.grid_info()  # type: ignore[attr-defined]
        return {"grid": {k: str(info.get(k)) for k in _GRID if k in info}}
    if manager == "place":
        info = w.place_info()  # type: ignore[attr-defined]
        keys = _PLACE
        if str(info.get("in", "")) and w.nametowidget(str(info["in"])).winfo_class() == "TCombobox":
            keys = (
                "relx",
                "rely",
                "anchor",
            )  # beside the arrow: measured on screen, font-dependent
        return {"place": {k: str(info.get(k)) for k in keys if info.get(k) not in (None, "")}}
    return {manager: {}} if manager else {}


def _container(w: tk.Misc, node: dict[str, Any]) -> None:
    """How a box lays out what it holds: pack order, grid weights, propagation."""
    # by position among the children: Tk's own names (!button12) depend on what
    # else the app has built
    kids = [str(c) for c in w.winfo_children()]
    node["pack_order"] = [kids.index(str(s)) for s in w.pack_slaves() if str(s) in kids]
    cols, rows = w.grid_size()
    weights = {}
    for axis, count, conf in (
        ("col", cols, w.grid_columnconfigure),
        ("row", rows, w.grid_rowconfigure),
    ):
        for i in range(count):
            c = conf(i)
            if isinstance(c, dict) and (
                int(c.get("weight", 0)) or int(c.get("minsize", 0)) or c.get("uniform")
            ):
                weights[f"{axis}{i}"] = [
                    int(c.get("weight", 0)),
                    int(c.get("minsize", 0)),
                    str(c.get("uniform") or ""),
                ]
    if weights:
        node["grid_conf"] = weights
    if not w.pack_propagate():  # type: ignore[call-arg]
        node["pack_propagate"] = False
    if not w.grid_propagate():  # type: ignore[call-arg]
        node["grid_propagate"] = False


def _ttk_extras(w: tk.Misc, node: dict[str, Any]) -> None:
    if isinstance(w, ttk.Widget):
        node["ttk_state"] = sorted(str(s) for s in w.state())  # type: ignore[no-untyped-call]
    if isinstance(w, ttk.Notebook):
        node["tabs"] = [
            [_plain(w.tab(i, "text")), str(w.tab(i, "state"))] for i in range(len(w.tabs()))
        ]
    if isinstance(w, ttk.Treeview):
        # the columns' widths are left out: many are measured from their text, and
        # a font drawn a pixel wider on another machine is not a change
        node["headings"] = [
            [_plain(w.heading(c, "text")), str(w.column(c, "anchor"))]
            for c in ("#0", *w.cget("columns"))
        ]
    if isinstance(w, tk.Listbox):
        node["rows"] = w.size()
    last = w.index("end") if isinstance(w, tk.Menu) else None
    if isinstance(w, tk.Menu) and last is not None:
        node["entries"] = [
            [
                str(w.type(i)),
                _plain(w.entrycget(i, "label"))
                if w.type(i) not in ("separator", "tearoff")
                else "",
            ]
            for i in range(last + 1)
        ]


def _binds(w: tk.Misc, node: dict[str, Any]) -> None:
    binds = sorted(str(b) for b in w.bind())
    if binds:
        node["binds"] = binds
    if "<Configure>" in binds:  # a wrap that follows its room is measured on screen
        node.pop("wraplength", None)


def widget_tree(w: tk.Misc, depth: int = 0, names: _Names | None = None) -> dict[str, Any]:
    """*w* and everything inside it, in creation order."""
    if not _FONTS:
        _FONTS.update(_fonts())
    names = names or _Names()
    node: dict[str, Any] = {"class": w.winfo_class()}
    options = set(w.keys())  # cget("text") on an Entry would answer its -textvariable
    for name in _OPTIONS:
        if name in options:
            changed, value = _changed(w, name)
            if changed and value not in (None, ""):
                node[name] = _plain(value)
    for name in _HAS:
        if name in options:
            try:
                node[f"has_{name}"] = bool(str(w.cget(name)))
            except tk.TclError:
                pass
    for name in _VARS:
        if name in options:
            try:
                var = str(w.cget(name))
            except tk.TclError:
                continue
            if var:
                node[name] = names(w, var)
    _binds(w, node)
    _ttk_extras(w, node)
    node.update(_geometry(w))
    if isinstance(
        w, tk.Frame | tk.LabelFrame | ttk.Frame | ttk.LabelFrame | tk.Toplevel | tk.Canvas
    ):
        _container(w, node)
    kids = w.winfo_children()
    if kids and depth < 40:
        node["children"] = [widget_tree(c, depth + 1, names) for c in kids]
    return node


def recipe_settings(tab: object, replacements: dict[str, str] | None = None) -> dict[str, Any]:
    """What a Builder recipe saves for *tab*: each setting's path and starting value
    (paths in the values made machine-neutral, as in :func:`normalise_command`)."""
    from tabs.builder.step_mode import variables

    out: dict[str, Any] = {}
    seen: set[str] = set()
    for path, var in sorted(variables(tab).items()):
        if str(var) in seen:  # one setting kept under a second name: counted once
            continue
        seen.add(str(var))
        try:
            value = var.get()
        except tk.TclError:
            value = "<unset>"
        if isinstance(value, str):
            value = normalise_command([value], replacements or {})[0]
        out[path] = value if isinstance(value, (str, int, float, bool)) else str(value)
    return out


_TMP = re.compile(r"(/tmp|/var/folders)/[^\s'\"]*?/")
_RANDOM = re.compile(r"\b([A-Za-z]+_)[a-z0-9_]{8}(?=/)")  # tempfile.mkdtemp's names


_APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_HOME = os.path.expanduser("~")


def normalise_command(cmd: list[str], replacements: dict[str, str]) -> list[str]:
    """*cmd* with machine-specific paths swapped for names, so it compares anywhere."""
    out = []
    for arg in cmd:
        s = str(arg)
        for real, name in {**replacements, _APP: "<app>", _HOME: "<home>"}.items():
            if real:
                s = s.replace(real, name)
        out.append(_RANDOM.sub(r"\1XXXXXXXX", _TMP.sub("<tmp>/", s)))
    return out


def load(tool: str) -> dict[str, Any] | None:
    path = os.path.join(GOLDEN_DIR, f"{tool}.json")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def save(tool: str, data: dict[str, Any]) -> None:
    os.makedirs(GOLDEN_DIR, exist_ok=True)
    with open(os.path.join(GOLDEN_DIR, f"{tool}.json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False, sort_keys=True)
        fh.write("\n")
