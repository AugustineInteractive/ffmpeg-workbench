"""A Tk variable or picture let go of on a worker thread is freed on the Tk
thread instead (freeing it on the worker would crash the program)."""

from __future__ import annotations

import gc
import threading
import tkinter as tk

import pytest


def _let_go_on_a_worker(holder: list[object]) -> None:
    def worker() -> None:
        holder.clear()  # the last reference dies here, on the worker

    t = threading.Thread(target=worker)
    t.start()
    t.join()


@pytest.mark.gui
def test_a_variable_freed_on_a_worker(ui):
    from tabs.kit import tk_release as core_ui

    root = ui.app
    var = tk.StringVar(master=root, value="hello")
    name = str(var)
    holder: list[object] = [var]
    del var
    before = core_ui.released_off_thread()
    _let_go_on_a_worker(holder)
    gc.collect()
    assert core_ui.released_off_thread() == before + 1
    assert root.getboolean(root.call("info", "exists", name))  # not freed on the worker
    ui.pump(0.2)
    assert not root.getboolean(root.call("info", "exists", name))  # freed on the Tk thread


@pytest.mark.gui
def test_a_picture_freed_on_a_worker(ui):
    from tabs.kit import tk_release as core_ui

    root = ui.app
    pic = tk.PhotoImage(master=root, width=4, height=4)
    name = str(pic)
    holder: list[object] = [pic]
    del pic
    before = core_ui.released_off_thread()
    _let_go_on_a_worker(holder)
    assert core_ui.released_off_thread() == before + 1
    ui.pump(0.2)
    assert name not in root.image_names()


@pytest.mark.gui
def test_on_the_tk_thread_nothing_changes(ui):
    from tabs.kit import tk_release as core_ui

    root = ui.app
    before = core_ui.released_off_thread()
    var = tk.StringVar(master=root, value="x")
    name = str(var)
    del var
    assert core_ui.released_off_thread() == before
    assert not root.getboolean(root.call("info", "exists", name))
