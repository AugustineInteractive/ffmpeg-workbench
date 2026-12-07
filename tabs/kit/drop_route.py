"""
tabs/kit/drop_route.py - put a dropped file in the file box made for it.

Lists a page's file boxes (:class:`~tabs.widgets.FileRow`) and asks
core/drop_route.py which one a file belongs in; the shell calls
:func:`route` before handing a file to the page's ``load_file``.
"""

from __future__ import annotations

import contextlib
import os
import tkinter as tk

from core import drop_route
from tabs.kit import dialogs


def _rows(page: tk.Misc) -> list[tk.Misc]:
    from tabs.widgets import FileRow

    out: list[tk.Misc] = []
    stack: list[tk.Misc] = [page]
    while stack:
        w = stack.pop()
        with contextlib.suppress(tk.TclError):
            stack.extend(reversed(w.winfo_children()))
        if isinstance(w, FileRow):
            out.append(w)
    return out


def _main_takes(page: tk.Misc, path: str) -> bool:
    kinds: tuple[str, ...] = getattr(page, "accepted_kinds", ("media",))
    return any(k == "any" or dialogs.is_kind(path, k) for k in kinds)


def _video_loaded(page: tk.Misc) -> bool:
    from tabs.kit import settings_capture as sc

    for v in sc.snapshot(page)["vars"].values():
        if isinstance(v, str) and os.path.isfile(v) and dialogs.kind_of(v) == "video":
            return True
    return False


def route(page: tk.Misc, path: str) -> bool:
    """Put *path* in the box on *page* made for its kind; False when it belongs to
    the page's main source (the caller then uses ``page.load_file``)."""
    from tabs.widgets import FileRow

    rows = [r for r in _rows(page) if isinstance(r, FileRow)]
    if not rows:
        return False
    boxes = [drop_route.Box(str(r), r.drop_kind, r.path) for r in rows]

    def accepts(p: str, kind: str) -> bool:
        return kind == "any" or dialogs.is_kind(p, kind)

    key = drop_route.choose(
        path,
        dialogs.kind_of(path),
        _main_takes(page, path),
        boxes,
        accepts,
        video_loaded=_video_loaded(page),
    )
    if key is None:
        return False
    row = next(r for r in rows if str(r) == key)
    row.set(path)
    row.flush()
    return True
