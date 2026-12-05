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

# machine-specific (detected encoders, Vulkan, this folder's path): kept out of git
GOLDEN_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".cache", "golden-pages")

#: options that describe what a widget shows or how it behaves
_OPTIONS = ("text", "label", "state", "orient", "from", "to", "resolution", "width", "show")
#: geometry options that decide the layout
_PACK = ("side", "fill", "expand", "anchor", "padx", "pady", "ipadx", "ipady")
_GRID = ("row", "column", "columnspan", "rowspan", "sticky", "padx", "pady")


_SIZE = re.compile(r"\d+(?:[.,]\d+)?\s?(?:[KMGT]i?B|kB|bytes)\b")


def _opt(w: tk.Misc, name: str) -> Any:
    options = w.keys()  # cget("text") on an Entry would answer its -textvariable
    if name not in options:
        return None
    try:
        value = w.cget(name)
    except (tk.TclError, ValueError):
        return None
    if isinstance(value, str):  # how much the app's folders hold changes run to run
        return _SIZE.sub("<size>", value)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)


def _geometry(w: tk.Misc) -> dict[str, Any]:
    manager = w.winfo_manager()
    if manager == "pack":
        info = w.pack_info()  # type: ignore[attr-defined]
        return {"pack": {k: str(info.get(k)) for k in _PACK if k in info}}
    if manager == "grid":
        info = w.grid_info()  # type: ignore[attr-defined]
        return {"grid": {k: str(info.get(k)) for k in _GRID if k in info}}
    return {manager: {}} if manager else {}


def widget_tree(w: tk.Misc, depth: int = 0) -> dict[str, Any]:
    """*w* and everything inside it, in creation order."""
    node: dict[str, Any] = {"class": w.winfo_class()}
    for name in _OPTIONS:
        value = _opt(w, name)
        if value not in (None, ""):
            node[name] = value
    if isinstance(w, ttk.Widget):
        node["ttk_state"] = sorted(str(s) for s in w.state())  # type: ignore[no-untyped-call]
    if isinstance(w, ttk.Combobox):
        node["values"] = [str(v) for v in w.cget("values")]
    node.update(_geometry(w))
    if isinstance(w, tk.Frame | tk.LabelFrame | ttk.Frame | ttk.LabelFrame | tk.Toplevel):
        # by position among the children: Tk's own names (!button12) depend on what
        # else the app has built
        kids = [str(c) for c in w.winfo_children()]
        node["pack_order"] = [kids.index(str(s)) for s in w.pack_slaves() if str(s) in kids]
    kids = w.winfo_children()
    if kids and depth < 40:
        node["children"] = [widget_tree(c, depth + 1) for c in kids]
    return node


def recipe_settings(tab: object, replacements: dict[str, str] | None = None) -> dict[str, Any]:
    """What a Builder recipe saves for *tab*: each setting's path and starting value
    (paths in the values made machine-neutral, as in :func:`normalise_command`)."""
    from tabs.builder.step_mode import variables

    out: dict[str, Any] = {}
    for path, var in sorted(variables(tab).items()):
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
