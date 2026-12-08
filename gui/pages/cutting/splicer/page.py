"""The Splicer: the page - the queue of segments (each a part of a clip), the
chosen one on the timeline and in the preview, and the join."""

from __future__ import annotations

import os
from typing import ClassVar

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import concat, filekinds
from core import ffmpeg as ff
from core.i18n import t, t_or
from core.ops.splicer import following_part
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.page import Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.time_fields import fps_of
from gui.kit.timeline import TimeRange
from gui.kit.var import BooleanVar, StringVar
from gui.pages.cutting.splicer import join
from gui.pages.cutting.splicer.segments import Segment


class SplicerPage(Page):
    TOOL = ToolId.SPLICER
    #: the output box's text has always been saved as out_var
    RECIPE_KEYS: ClassVar[dict[str, str]] = {"out_row.var": "out_var"}
    accepted_kinds: ClassVar[tuple[str, ...]] = ("video",)
    segmentsChanged = Signal()
    totalChanged = Signal()
    segmentPlay = Signal(float, float)

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.segments: list[Segment] = []
        self._sel_idx: int | None = None
        self._syncing = False
        self.preview = Preview()
        self._timeline = TimeRange(on_change=self._on_timeline_change)
        self._tl_pos_var = StringVar(t_or("splicer.sample.playhead", "Playhead: -"))
        self.out_row = SaveBox(suggest=self._suggest)
        self.reencode_var = BooleanVar(True)
        self.crf_var = StringVar("18")
        self.main_action = self._render

    @property
    def out_var(self) -> StringVar:
        return self.out_row.var

    def _suggest(self) -> str:
        return (
            self.suggest_output(self.segments[0].path, "spliced", ".mp4") if self.segments else ""
        )

    # ── what the window asks (tabs/kit/contracts.py) ─────────────────────────
    def transport(self) -> TimeRange:
        return self._timeline

    def mark_in(self) -> None:
        self._timeline.mark_in()

    def mark_out(self) -> None:
        self._timeline.mark_out()

    # ── what the QML shows ──────────────────────────────────────────────────
    def _g_segments(self) -> list[QObject]:
        return list(self.segments)

    def _g_chosen(self) -> int:
        return -1 if self._sel_idx is None else self._sel_idx

    def _g_total(self) -> str:
        active = [s for s in self.segments if s.include.get()]
        total = sum(s.length or 0.0 for s in active)
        return t("splicer.total", n=len(active), total=ff.format_time(total))

    def _g_timeline(self) -> QObject:
        return self._timeline

    segmentList = Property("QVariantList", _g_segments, notify=segmentsChanged)  # type: ignore[assignment]
    chosen = Property(int, _g_chosen, notify=segmentsChanged)  # type: ignore[assignment]
    totalText = Property(str, _g_total, notify=totalChanged)  # type: ignore[assignment]
    timeline = Property(QObject, _g_timeline, constant=True)  # type: ignore[assignment]

    @Slot(str)
    def act(self, what: str) -> None:
        {
            "add": self._add_segment,
            "last": self._remove_last,
            "up": self._move_up,
            "down": self._move_down,
            "again": self._duplicate,
            "remove": self._remove_selected,
            "play": self._play_selected,
        }[what]()

    @Slot(int)
    def choose(self, index: int) -> None:
        if 0 <= index < len(self.segments):
            self._select_row(index)

    @Slot(float, float)
    def streamRange(self, start: float, end: float) -> None:
        self.preview.play(seconds=max(0.1, end - start), loop=False)

    # ── the segments ────────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        """A dropped video is added as a segment."""
        if filekinds.kind_of(path) != "video":
            return False
        self._add_segment(path)
        return True

    def _add_segment(self, path: str = "") -> None:
        path = path or dialogs.ask_open("video", title=t("splicer.select_source_clip"))
        if not path:
            return
        info = ff.try_probe(path)
        dur = info.duration if info else 0.0
        self._insert(len(self.segments), path, dur, (0.0, dur))

    def _insert(self, idx: int, path: str, dur: float, span: tuple[float, float]) -> None:
        """A segment of *path* (*dur* s long) from *span* (start, end), at *idx*; selected."""
        seg = Segment(path, dur, span)
        seg.changed.connect(self.totalChanged.emit)
        self.segments.insert(idx, seg)
        if not self.out_var.get().strip():
            self.out_var.set(self._suggest())
        self._select_row(idx)
        self.totalChanged.emit()

    def _duplicate(self) -> None:
        """The selected clip again, just after it, from where that segment ends:
        the next part of the same clip without looking for the file again."""
        if self._sel_idx is None or self._sel_idx >= len(self.segments):
            dialogs.showinfo(t("splicer.select_row_title"), t("splicer.select_row_message"))
            return
        seg = self.segments[self._sel_idx]
        span = following_part(seg.end.get(), seg.dur)
        self._insert(self._sel_idx + 1, seg.path, seg.dur, span)

    def _remove_selected(self) -> None:
        if self._sel_idx is None or self._sel_idx >= len(self.segments):
            dialogs.showinfo(t("splicer.select_row_title"), t("splicer.select_row_message"))
            return
        idx = self._sel_idx
        self.segments.pop(idx)
        self._sel_idx = None
        if self.segments:
            self._select_row(min(idx, len(self.segments) - 1))
        self._changed()

    def _remove_last(self) -> None:
        if self.segments:
            self.segments.pop()
            if self._sel_idx is not None and self._sel_idx >= len(self.segments):
                self._sel_idx = len(self.segments) - 1 if self.segments else None
            self._changed()

    def _move_up(self) -> None:
        self._move(-1)

    def _move_down(self) -> None:
        self._move(1)

    def _move(self, direction: int) -> None:
        if self._sel_idx is None:
            dialogs.showinfo(t("splicer.select_row_title"), t("splicer.select_row_message"))
            return
        idx = self._sel_idx
        new_idx = idx + direction
        if new_idx < 0 or new_idx >= len(self.segments):
            return
        self.segments[idx], self.segments[new_idx] = self.segments[new_idx], self.segments[idx]
        self._select_row(new_idx)

    def _changed(self) -> None:
        self.segmentsChanged.emit()
        self.totalChanged.emit()

    def _select_row(self, idx: int) -> None:
        old = self.segments[self._sel_idx] if self._sel_idx is not None else None
        self._sel_idx = idx
        seg = self.segments[idx]
        self._timeline.set_duration(seg.dur, fps_of(seg.path))
        try:
            s, e = ff.parse_time(seg.start.get()), ff.parse_time(seg.end.get())
        except ValueError:
            s, e = 0.0, seg.dur
        self._syncing = True
        try:
            self._timeline.set_range(s, e)
            self._timeline.set_playhead(s)
        finally:
            self._syncing = False
        if old is None or old.path != seg.path:
            self.preview.load(seg.path, seg.dur, s)
        else:
            self.preview.show(s)
        self.segmentsChanged.emit()

    def _on_timeline_change(self, start: float, end: float, playhead: float) -> None:
        """The timeline moved: the chosen segment's in and out follow it."""
        self._tl_pos_var.set(t("splicer.playhead_range", playhead=playhead, start=start, end=end))
        if self._syncing or self._sel_idx is None or self._sel_idx >= len(self.segments):
            return
        seg = self.segments[self._sel_idx]
        seg.start.set(f"{start:.3f}")
        seg.end.set(f"{end:.3f}")
        self.preview.show(playhead)

    def _play_selected(self) -> None:
        if self._sel_idx is None or self._sel_idx >= len(self.segments):
            return
        seg = self.segments[self._sel_idx]
        try:
            s, e = ff.parse_time(seg.start.get()), ff.parse_time(seg.end.get())
        except ValueError:
            return
        if e > s:
            self.segmentPlay.emit(s, e)

    # ── the render ──────────────────────────────────────────────────────────
    def _pieces(self, segs: list[Segment]) -> list[concat.Piece]:
        pieces: list[concat.Piece] = []
        for i, seg in enumerate(segs, start=1):
            try:
                ss = ff.parse_time(seg.start.get())
                ee = ff.parse_time(seg.end.get())
            except ValueError:
                raise ValueError(t("splicer.bad_time").format(n=i)) from None
            if ee <= ss:
                raise ValueError(t("splicer.empty_segment").format(n=i))
            pieces.append(concat.Piece.of(seg.path, ss, ee))
        return pieces

    def _render(self) -> None:
        active = [s for s in self.segments if s.include.get()]
        if not active:
            dialogs.showwarning(t("splicer.no_segments_title"), t("splicer.no_segments_message"))
            return
        try:
            pieces = self._pieces(active)
        except (ValueError, ff.ProbeError) as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        inputs = sorted({p.path for p in pieces})
        out = self.out_var.get().strip() or self.suggest_output(pieces[0].path, "spliced", ".mp4")
        out = self.confirm_output(out, inputs)
        if not out:
            return
        self.out_var.set(out)
        container = os.path.splitext(out)[1].lstrip(".").lower() or "mp4"
        if not self.reencode_var.get():
            problems = concat.copy_compatibility([p.info for p in pieces])
            if not problems:
                join.splice_copy(self, pieces, out, inputs)
                return
            if not self._agree_to_reencode(problems):
                return
            self.reencode_var.set(True)
        join.splice_reencode(self, pieces, out, inputs, container)

    @staticmethod
    def _agree_to_reencode(problems: list[str]) -> bool:
        return dialogs.askyesno(
            t("batch_joiner.files_differ"),
            t("splicer.not_copyable")
            + "\n\n"
            + "\n".join("• " + x for x in problems[:8])
            + "\n\n"
            + t("batch_joiner.offer_reencode"),
        )
