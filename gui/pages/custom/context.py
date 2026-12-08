"""Custom tabs: what the blocks of one tab share - the files in and out, the values
by name, the log, and who wants to hear when the file or the result changes.
Each block is handed this when it is made (it never reaches into the page or
into another block)."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from core import ffmpeg as ff
from core import paths
from core.custom_tabs import BlockKind, TabDesign

if TYPE_CHECKING:
    from gui.pages.custom.blocks import BlockItem

logger = logging.getLogger("crossfader.custom_tabs")


class TabContext:
    """One custom tab's shared facts, for *page* made from *design*."""

    def __init__(self, page: Any, design: TabDesign) -> None:
        self.page = page
        self.design = design
        self.workdir = paths.temp_dir("custom_")
        self.views: dict[str, BlockItem] = {}  # by block uid, top to bottom
        self.result = ""  # the file the actions made last
        self.result_from = 0.0  # where in the main file the result starts ("Try it" makes a piece)
        self.moment = 0.0  # the moment the previews show (where "Try it" starts)
        self.save_soon: Callable[[], object] = lambda: None  # the page keeps the design
        self.set_up: Callable[[str], object] = lambda _uid: None  # a tool block's page
        self.run: Callable[[str], object] = lambda _uid: None  # every action ("") or one
        self.try_out: Callable[[], object] = lambda: None
        self.commands: Callable[[], str] = lambda: ""
        self.cancel: Callable[[], object] = lambda: None
        self._source_heard: list[Callable[[str], object]] = []
        self._result_heard: list[Callable[[str], object]] = []
        self._info: dict[str, ff.MediaInfo | None] = {}

    # ── the files ───────────────────────────────────────────────────────────
    def _paths(self, kind: BlockKind) -> list[str]:
        return [
            v.value() or ""
            for v in self.views.values()
            if v.block.kind is kind and v.value() is not None
        ]

    def main_source(self) -> str:
        """The tab's main file ({source}): its first file block's."""
        found = self._paths(BlockKind.SOURCE)
        return found[0] if found else ""

    def extra_sources(self) -> list[str]:
        """The other file blocks' files ({source2}, {source3}...)."""
        return self._paths(BlockKind.SOURCE)[1:]

    def info(self, path: str = "") -> ff.MediaInfo | None:
        """What ffprobe says about *path* (the main file when not given), kept."""
        path = path or self.main_source()
        if not path or not os.path.isfile(path):
            return None
        if path not in self._info:
            self._info[path] = ff.try_probe(path)
        return self._info[path]

    def output(self) -> str:
        """Where the result is saved: the output block's file (or a name made up)."""
        found = self._paths(BlockKind.OUTPUT)
        if found and found[0]:
            return found[0]
        return self.suggest()

    def out_ext(self) -> str:
        """The kind of file the result is: what the last action makes."""
        for view in reversed(list(self.views.values())):
            ext = view.makes()
            if ext:
                return ext
        return ".mp4"

    def default_ext(self) -> str:
        """The kind of file a command writing a plain {output} makes: the output
        block's choice (.mp4 without one)."""
        for v in self.views.values():
            if v.block.kind is BlockKind.OUTPUT:
                ext = str(v.block.options.get("ext") or ".mp4")
                return ext if ext.startswith(".") else "." + ext
        return ".mp4"

    def suggest(self) -> str:
        src = self.main_source()
        name = self.design.name.lower().replace(" ", "_")[:30] or "custom"
        return self.page.suggest_output(src, name, self.out_ext()) if src else ""

    # ── the values ──────────────────────────────────────────────────────────
    def values(self) -> dict[str, str]:
        """Every named value block's value ({value:name})."""
        out: dict[str, str] = {}
        for v in self.views.values():
            value = v.value()
            if v.block.kind not in (BlockKind.SOURCE, BlockKind.OUTPUT) and v.block.name:
                if value is not None:
                    out[v.block.name] = value
        return out

    def times(self) -> tuple[str, str]:
        """The time range block's start and end ({start}, {end}): ("", "") without one."""
        for v in self.views.values():
            if v.block.kind is BlockKind.TIME_RANGE:
                start, _sep, end = (v.value() or "").partition("|")
                return start, end
        return "", ""

    def moment_now(self) -> float:
        """The moment the previews show (where "Try it" starts)."""
        for v in self.views.values():
            at = v.position()
            if at is not None:
                self.moment = at
                break
        return self.moment

    # ── news ────────────────────────────────────────────────────────────────
    def on_source(self, heard: Callable[[str], object]) -> None:
        self._source_heard.append(heard)

    def source_changed(self, path: str) -> None:
        for heard in list(self._source_heard):
            heard(path)

    def on_result(self, heard: Callable[[str], object]) -> None:
        self._result_heard.append(heard)

    def made(self, path: str) -> None:
        self.result = path
        for heard in list(self._result_heard):
            heard(path)

    def forget_listeners(self) -> None:
        """The blocks are being made again: the old ones stop listening."""
        self._source_heard.clear()
        self._result_heard.clear()

    def log(self, line: str) -> None:
        self.page.log_line(line)
