"""Installed from a package the app's own folder (/opt/ffmpeg-workbench) belongs to
root: no page may need to write inside it just to open."""

from __future__ import annotations

import os
import tkinter as tk

import pytest

APP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _tools() -> list[object]:
    from tabs.registry import PAGES

    return list(PAGES)


@pytest.mark.gui
@pytest.mark.parametrize("tool", _tools(), ids=str)
def test_a_page_opens_in_a_read_only_install(ui, tool, monkeypatch):
    from tabs.registry import PAGES

    real_makedirs, real_mkdir = os.makedirs, os.mkdir

    def guard(path: object) -> None:
        where = os.path.abspath(os.fspath(path))  # type: ignore[arg-type]
        if where.startswith(APP + os.sep) and not os.path.isdir(where):
            raise PermissionError(13, "read-only install", where)

    def makedirs(path, *a, **k):
        guard(path)
        return real_makedirs(path, *a, **k)

    def mkdir(path, *a, **k):
        guard(path)
        return real_mkdir(path, *a, **k)

    monkeypatch.setattr(os, "makedirs", makedirs)
    monkeypatch.setattr(os, "mkdir", mkdir)
    win = tk.Toplevel(ui.app)
    win.withdraw()
    try:
        page = PAGES[tool](win)  # raises if it tries to make a folder in the app's own
        page.pack(fill="both", expand=True)
        ui.wait_idle(timeout=60)  # its background checks report back before it goes
        ui.pump(0.2)
        page.on_app_closing()
    finally:
        win.destroy()
