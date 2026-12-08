"""The Contact Sheet's preview: a small sheet made in the background."""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass, replace

from core import ffmpeg as ff
from core import proc
from core.errors import CommandError
from core.ops import contact_sheet as cs

PREVIEW_W, PREVIEW_H = 880, 520


def smaller(info: ff.MediaInfo, layout: cs.Layout) -> tuple[cs.Layout, float]:
    """*layout* shrunk so the preview sheet is about the preview's width, and by how much."""
    full = cs.geometry(info, layout, 0)
    k = min(1.0, PREVIEW_W * 1.25 / max(full.width, 1))
    if k >= 1.0:
        return layout, 1.0
    small = replace(
        layout,
        tile_width=max(48, int(layout.tile_width * k)),
        gap=round(layout.gap * k),
        margin=round(layout.margin * k),
        border=max(1, round(layout.border * k)) if layout.border else 0,
    )
    return small, small.tile_width / layout.tile_width


def _shot_changes(src: str, threshold: float, cancel: Callable[[], bool]) -> list[float]:
    res = proc.run(cs.scene_cmd(src, threshold), timeout=None, cancel=cancel, merge_stderr=True)
    if not res.ok:
        raise CommandError("couldn't look for shot changes in this file")
    return cs.parse_cuts(res.stdout.splitlines())


@dataclass(frozen=True, kw_only=True)
class PreviewJob:
    """Makes a small sheet in the background (finding the shot changes first
    when needed, remembered in *cuts*); stops when a newer one is asked for."""

    sheet: cs.Plan  # the small layout and labels (times worked out here)
    info: ff.MediaInfo
    picking: cs.Picking
    threshold: float | None
    cuts: dict[tuple[str, float], list[float]]
    folder: str
    gen: int
    stale: Callable[[int], bool]

    def _stale(self) -> bool:
        return self.stale(self.gen)

    def make(self) -> str:
        cuts: list[float] = []
        if self.threshold is not None:
            key = (self.info.path, self.threshold)
            if key not in self.cuts:
                self.cuts[key] = _shot_changes(self.info.path, self.threshold, self._stale)
            cuts = self.cuts[key]
        p = cs.plan(self.info, self.sheet.layout, self.sheet.labels, self.picking, cuts)
        tiles = os.path.join(self.folder, f"p{self.gen}")
        os.makedirs(tiles, exist_ok=True)
        out = os.path.join(self.folder, f"sheet{self.gen}.png")
        try:
            cs.make(p, tiles, out, _quick_run, cancelled=self._stale, look=_quick_look)
        finally:
            shutil.rmtree(tiles, ignore_errors=True)
        return out


def _quick_run(cmd: list[str], _done: float) -> bool:
    return proc.run(cmd, timeout=60).ok


def _quick_look(cmd: list[str]) -> list[str]:
    return proc.run(cmd, timeout=60, merge_stderr=True).stdout.splitlines()
