"""Dropping files on the window.

Drag and drop comes from tkinterdnd2, which the release packages carry in
libs/.  That folder used to reach the import path only when the voices or the
network were first used, after the window had already tried (and failed) to
switch drag and drop on - so in every release, dropping a file did nothing.
The development setup has tkinterdnd2 installed elsewhere, which hid it."""

from __future__ import annotations

import os
import sys

import pytest

from core import deps
from tabs.kit import dialogs

#: Pages with nothing to drop a video into; a file dropped there opens in the Media Inspector.
NO_FILE_INPUT = {
    "Home",
    "Settings",
    "Video Downloader",
    "Preset Manager",
    "Media Generator",
    "Screen Recorder",
    "Watch Folder",  # watches a folder: a dropped file has no place there
}


def test_drag_and_drop_set_up_puts_libs_on_the_path_first(ui, monkeypatch):
    calls: list[str] = []
    real = deps.ensure_libs_on_path

    def recording() -> None:
        calls.append("libs")
        real()

    monkeypatch.setattr(deps, "ensure_libs_on_path", recording)
    ui.app.files.accept_drops(ui.app)
    assert calls, "accept_drops must put libs/ on the path before importing tkinterdnd2"


def test_drops_leave_the_menus_hidden(ui):
    """Registering the menu bar's menu as a drop target mapped it as a window of
    its own: a stray menu in the screen's top-left corner on every launch (X11)."""
    import tkinter as tk

    ui.app.files.accept_drops(ui.app)
    ui.pump(0.3)
    menus = [w for w in ui.app.winfo_children() if isinstance(w, tk.Menu)]
    assert menus and not any(m.winfo_ismapped() for m in menus)
    assert ui.app.files.drag_and_drop


def test_main_puts_libs_on_the_path_before_the_window():
    with open(
        os.path.join(os.path.dirname(os.path.dirname(__file__)), "main.py"), encoding="utf-8"
    ) as fh:
        src = fh.read()
    import re

    prepare = src[src.index("def _prepare(") :]
    prepare = prepare[: prepare.index("\ndef ")]
    assert "ensure_libs_on_path()" in prepare
    # every place that makes the window prepares first (the window, and --job)
    for m in re.finditer(r"from shell\.app import App", src):
        body = src[src.rindex("\ndef ", 0, m.start()) : m.start()]
        assert "_prepare()" in body, body[:60]


def test_libs_folder_is_added_when_present(tmp_path, monkeypatch):
    libs = tmp_path / "libs"
    libs.mkdir()
    monkeypatch.setattr(deps, "_LIBS_DIR", str(libs))
    monkeypatch.setattr(sys, "path", [p for p in sys.path if p != str(libs)])
    deps.ensure_libs_on_path()
    assert str(libs) in sys.path


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("clip.MP4", "video"),
        ("song.flac", "audio"),
        ("photo.jpeg", "image"),
        ("words.srt", "subtitle"),
        ("script.txt", "text"),
        ("thing.xyz", "other"),
    ],
)
def test_kind_of(name, kind):
    assert dialogs.kind_of(name) == kind


@pytest.mark.gui
def test_every_page_with_a_file_input_takes_a_dropped_video(ui, media):
    """Dropping a video on a tool loads it there; only pages with nothing to
    load it into hand it to the Media Inspector."""
    missed = []
    for name in ui.page_names():
        if name in NO_FILE_INPUT:
            continue
        ui.open(name)
        ui.app.update()
        before = ui.app.pages.current
        took = ui.app.files.open([media["h264"]])
        ui.app.update()
        if not took or ui.app.pages.current != before:
            missed.append(name)
    assert not missed, f"these pages ignore a dropped video: {missed}"


@pytest.mark.gui
def test_dropped_files_go_where_they_belong(ui, media):
    mixer = ui.open("Audio Mixer")
    assert mixer.load_file(media["mp3"])
    assert mixer.tracks[-1].path_var.get() == media["mp3"]

    intro = ui.open("Intro/Outro Maker")
    assert intro.load_file(media["png"])
    assert intro.card.bg_kind() == "file"
    assert intro.load_file(media["h264"])
    assert intro.attach_key() == "before"

    splicer = ui.open("The Splicer")
    count = len(splicer.segments)
    assert splicer.load_file(media["h264"])
    assert len(splicer.segments) == count + 1


@pytest.mark.gui
def test_drag_and_drop_is_switched_on(ui):
    """The main window can't be a drop target itself (tkinterdnd2 adds its
    methods to widgets only); registering it first used to abort the set-up."""
    pytest.importorskip("tkinterdnd2")
    ui.app.files.drag_and_drop = False
    ui.app.files.accept_drops(ui.app, ui.app.content)
    assert ui.app.files.drag_and_drop
