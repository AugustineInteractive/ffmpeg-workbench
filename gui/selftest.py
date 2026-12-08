"""gui/selftest.py - ``--self-test``: check an installation without a person.

The bundled programs are found and run, a short test encode works, and every
tool page loads (its Python half and its QML).  Prints what it checked; the
exit code is 1 on any problem."""

from __future__ import annotations

import logging
import os
import tempfile
import time
from typing import TYPE_CHECKING

from PySide6.QtCore import QCoreApplication

from core import ffmpeg as ff
from core.hardware import find_binary
from core.tools import ToolId
from gui.shell import BrokenPage

if TYPE_CHECKING:
    from gui.app import Window

logger = logging.getLogger("crossfader.gui.selftest")


def _settle(seconds: float = 0.05) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QCoreApplication.processEvents()


def run(window: Window) -> int:
    problems: list[str] = []
    for tool in ("ffmpeg", "ffprobe"):
        path = find_binary(tool)
        print(f"{tool:8} {path} -> {ff.version_of(path) if path else 'MISSING'}")
        if not path:
            problems.append(f"{tool} missing")
    out = os.path.join(tempfile.mkdtemp(prefix="selftest_"), "t.mp4")
    res = ff.run(ff.test_encode_cmd(out))
    info = ff.try_probe(out)
    ok = res.ok and info is not None and info.has_video and info.has_audio
    print("encode  ", "ok" if ok else res.error_summary)
    if not ok:
        problems.append("test encode failed")
    for tool in ToolId:
        try:
            page = window.shell.page(tool.value)
            window.root.open(tool.value)
            _settle()
            if isinstance(page, BrokenPage):
                problems.append(f"tool failed to load: {tool.value}")
            elif window.root.pageItem(tool.value) is None:
                problems.append(f"page not drawn: {tool.value}")
        except Exception as exc:  # report every problem, not just the first
            logger.debug("self-test: %s", tool, exc_info=True)
            problems.append(f"{tool.value}: {exc}")
    print(f"pages    {len(ToolId)} checked")
    for problem in problems:
        print("PROBLEM:", problem)
    return 1 if problems else 0
