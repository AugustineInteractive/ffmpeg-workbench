"""Python's cycle collector runs on the window's thread only (core/ui.py): a Tk
object freed by a worker thread's collection would abort the program."""

import gc
from collections.abc import Callable

from core import ui


class _Loop:
    def __init__(self) -> None:
        self.calls: list[tuple[int, Callable[[], object]]] = []

    def after(self, ms, func, /):
        self.calls.append((ms, func))
        return str(len(self.calls))

    def after_cancel(self, _id, /) -> None:
        pass


def test_the_collector_moves_to_the_window_thread():
    was_enabled, state = (
        gc.isenabled(),
        (ui._state.root, ui._state.main_ident, ui._state.collecting),
    )
    loop = _Loop()
    try:
        ui._state.collecting = False
        with ui.hosted_by(loop):
            assert not gc.isenabled()  # never on its own, on a worker
            collect = [f for ms, f in loop.calls if ms == ui._COLLECT_MS]
            assert collect
            collect[0]()  # one round, on this (the window's) thread
            assert any(ms == ui._COLLECT_MS for ms, _f in loop.calls[1:])  # and again later
    finally:
        ui._state.root, ui._state.main_ident, ui._state.collecting = state
        if was_enabled:
            gc.enable()
