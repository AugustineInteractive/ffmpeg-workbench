"""Multi-Clip Sequencer: the page

Line up clips, trim each one (type times, drag the handles, or set them from the
preview), and join them into one video.  Clips of any size, frame rate or codec
are normalised in a single pass (core/concat.py); identical clips can also be
joined losslessly, with trims moving to keyframes.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any, ClassVar

from PySide6.QtCore import Property, Signal, Slot

from core import concat
from core import ffmpeg as ff
from core.i18n import t
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.time_fields import Span, fps_of
from gui.kit.timeline import TimeRange
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.pages.cutting.sequencer.join import SIZES, Clip, encoded_command, lossless_command


class SequencerPage(Page):
    TOOL = ToolId.MULTI_CLIP_SEQUENCER
    accepted_kinds: ClassVar[tuple[str, ...]] = ("video",)
    clipsChanged = Signal()
    clipPlay = Signal(float, float)

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.clips: list[Clip] = []
        self._chosen = -1
        self._syncing = False
        self.preview = Preview()
        self.timeline = TimeRange(on_change=self._moved)
        self.pos_var = DoubleVar(0.0)
        self.trim = Span(
            start="", joiner=t("sequencer.out"), here=self._here, on_change=self._typed
        )
        self.size_var = StringVar(SIZES["first"])
        self.lossless_var = BooleanVar(False)
        self.chapters_var = BooleanVar(False)
        self.dip_var = BooleanVar(False)
        self.dip_len_var = StringVar("0.5")
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.out_row = SaveBox(suggest=self._suggest)
        self.main_action = self._render

    def _here(self) -> float:
        return self.timeline.get_playhead()

    def transport(self) -> TimeRange:
        return self.timeline

    def mark_in(self) -> None:
        self.trim.start.use_here()

    def mark_out(self) -> None:
        self.trim.end.use_here()

    # ── what the QML shows ──────────────────────────────────────────────────
    def _g_rows(self) -> list[dict[str, Any]]:
        return [
            {
                "name": os.path.basename(c.path),
                "start": ff.format_time(c.start),
                "end": ff.format_time(c.end),
                "length": f"{c.end - c.start:.2f}s",
            }
            for c in self.clips
        ]

    def _g_chosen(self) -> int:
        return self._chosen

    def _g_total(self) -> str:
        total = sum(c.end - c.start for c in self.clips)
        return t("sequencer.clips_clips_total", clips=len(self.clips), total=ff.format_time(total))

    def _g_sizes(self) -> list[str]:
        return list(SIZES.values())

    rows = Property("QVariantList", _g_rows, notify=clipsChanged)  # type: ignore[assignment]
    chosen = Property(int, _g_chosen, notify=clipsChanged)  # type: ignore[assignment]
    totalText = Property(str, _g_total, notify=clipsChanged)  # type: ignore[assignment]
    sizeChoices = Property("QVariantList", _g_sizes, constant=True)  # type: ignore[assignment]

    @Slot(str)
    def act(self, what: str) -> None:
        actions: dict[str, Callable[[], object]] = {
            "add": self._add,
            "up": self._move_up,
            "down": self._move_down,
            "remove": self._remove,
            "clear": self._clear,
            "apply": self._apply_trim,
            "play": self._play,
        }
        actions[what]()

    @Slot(int)
    def choose(self, index: int) -> None:
        if 0 <= index < len(self.clips):
            self._chosen = index
            self._selected()
            self.clipsChanged.emit()

    @Slot(float, float)
    def streamRange(self, start: float, end: float) -> None:
        self.preview.play(seconds=max(0.1, end - start), loop=False)

    # ── the list ────────────────────────────────────────────────────────────
    def add_paths(self, paths: list[str]) -> int:
        added = 0
        for p in paths:
            info = ff.try_probe(p)
            if info is not None and info.has_video and info.duration > 0:
                self.clips.append(Clip(p, info.duration, 0.0, info.duration))
                added += 1
        if added:
            if not self.out_row.path:
                self.out_row.set(self._suggest())
            self.choose(len(self.clips) - 1)
        self.clipsChanged.emit()
        return added

    def load_file(self, path: str) -> bool:
        return self.add_paths([path]) > 0

    def _add(self) -> None:
        self.add_paths(self.pick_sources("video"))

    def _index(self) -> int | None:
        return self._chosen if 0 <= self._chosen < len(self.clips) else None

    def _move_up(self) -> None:
        self._move(-1)

    def _move_down(self) -> None:
        self._move(1)

    def _move(self, d: int) -> None:
        i = self._index()
        if i is not None and 0 <= i + d < len(self.clips):
            self.clips[i], self.clips[i + d] = self.clips[i + d], self.clips[i]
            self._chosen = i + d
            self.clipsChanged.emit()

    def _remove(self) -> None:
        i = self._index()
        if i is not None:
            del self.clips[i]
            self._chosen = min(i, len(self.clips) - 1)
            if self._chosen >= 0:
                self._selected()
            self.clipsChanged.emit()

    def _clear(self) -> None:
        self.clips.clear()
        self._chosen = -1
        self.preview.clear()
        self.timeline.set_duration(0.0)
        self.clipsChanged.emit()

    # ── the chosen clip's trim ──────────────────────────────────────────────
    def _selected(self) -> None:
        i = self._index()
        if i is None:
            return
        c = self.clips[i]
        self._syncing = True
        try:
            self.timeline.set_duration(c.duration, fps_of(c.path))
            self.timeline.set_range(c.start, c.end)
            self.timeline.set_playhead(c.start)
            self.trim.set(c.start, c.end)
        finally:
            self._syncing = False
        self.pos_var.set(c.start)
        self.preview.load(c.path, c.duration, c.start)

    def _typed(self) -> None:
        if self._syncing or self._index() is None:
            return
        try:
            a, b = self.trim.span(self.timeline.duration)
        except ValueError:
            return
        self.timeline.set_range(a, self.timeline.duration if b is None else b)

    def _moved(self, start: float, end: float, pos: float) -> None:
        self._syncing = True
        try:
            self.trim.set(start, end)
        finally:
            self._syncing = False
        self.pos_var.set(pos)
        if self.preview.path:
            self.preview.show(pos)

    def _apply_trim(self) -> None:
        i = self._index()
        if i is None:
            return
        c = self.clips[i]
        try:
            a, until = self.trim.span(c.duration)
            b = c.duration if until is None else until
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        b = min(b, c.duration)
        if not 0 <= a < b:
            dialogs.showwarning(
                t("common.warning"), t("sequencer.in_must_be_before_out_inside_the")
            )
            return
        c.start, c.end = a, b
        self.clipsChanged.emit()

    def _play(self) -> None:
        try:
            a, b = self.trim.span(self.timeline.duration)
        except ValueError:
            return
        if self.preview.path:
            self.clipPlay.emit(a, self.timeline.duration if b is None else b)

    def _suggest(self) -> str:
        return self.suggest_output(self.clips[0].path, "sequence") if self.clips else ""

    # ── the render ──────────────────────────────────────────────────────────
    def _clips_ready(self) -> bool:
        """At least one clip, and every clip's file still there (else say so)."""
        if not self.clips:
            dialogs.showwarning(t("common.warning"), t("sequencer.add_at_least_one_clip"))
            return False
        missing = [c.path for c in self.clips if not os.path.isfile(c.path)]
        if missing:
            dialogs.showwarning(
                t("common.warning"), t("sequencer.missing_clip_missing", missing=missing[0])
            )
            return False
        return True

    def _render(self) -> None:
        if not self._clips_ready():
            return
        out = self.confirm_output(
            self.out_row.path or self._suggest(), [c.path for c in self.clips]
        )
        if not out:
            return
        self.out_row.set(out)
        pieces = [concat.Piece.of(c.path, c.start, c.end) for c in self.clips]
        total = sum(p.length for p in pieces)
        if self.dip_var.get() and not self.lossless_var.get():
            try:
                dip = common.number(self.dip_len_var.get(), t("sequencer.dip_name"), 0.05, 5)
            except ValueError as exc:
                dialogs.showwarning(t("common.warning"), str(exc))
                return
            pieces = concat.dip_to_black(pieces, dip)
        if self.lossless_var.get():
            cmd = lossless_command(self, out, pieces)
            if cmd is None:
                return
        else:
            cmd, total = encoded_command(self, out, pieces)
        if self.chapters_var.get():
            cmd = concat.add_clip_chapters(cmd, pieces)
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=total,
            output=out,
            inputs=[c.path for c in self.clips],
            name="Sequencer",
        )
