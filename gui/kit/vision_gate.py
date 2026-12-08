"""gui/kit/vision_gate.py - making sure the Vision pack (core/packs.py) is ready
before a tool uses it: at once when it is, after unpacking it (with a progress
bar) the first time a portable copy uses it, or with a word of explanation when
this copy doesn't have it."""

from __future__ import annotations

from collections.abc import Callable

from core import packs, tasks
from core.i18n import t_or
from gui.kit import dialogs
from gui.kit.popups import Busy


def _title() -> str:
    return t_or("vision.title", "Vision pack")


def with_vision(then: Callable[[], object]) -> None:
    """Run *then* (on the window's thread) once the Vision pack can be used."""
    state = packs.state(packs.VISION)
    if state == "missing":
        dialogs.showerror(
            _title(),
            t_or(
                "vision.missing",
                "This copy of FFmpeg Workbench has no Vision pack (the AI models behind "
                "background removal, tracking, face effects and highlights).  Download the full "
                "app from the releases page to use this.",
            ),
        )
        return
    if state == "ready":
        packs.ensure(packs.VISION)
        then()
        return
    busy = Busy(
        _title(),
        t_or(
            "vision.unpacking",
            "Getting the AI models ready - this happens once.\nIt takes a moment.",
        ),
    )

    def done(_folder: str | None) -> None:
        busy.close()
        then()

    def failed(exc: BaseException) -> None:
        busy.close()
        dialogs.showerror(_title(), str(exc))

    tasks.submit(
        lambda: packs.ensure(packs.VISION, progress=busy.set),
        on_done=done,
        on_error=failed,
        name="UnpackVision",
    )
