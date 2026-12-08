"""Manual Multi-Splitter: the page - the source, the timeline to pick parts on, the
list of clips, and the job that saves each as its own file."""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Sequence
from typing import Any, ClassVar

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ffmpeg as ff
from core import outputs
from core.i18n import t, t_or
from core.ops.splitter import MAX_CLIPS, suffix_for
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.page import FileBox, Page
from gui.kit.preview import Preview
from gui.kit.time_fields import fps_of
from gui.kit.timeline import TimeRange
from gui.kit.var import BooleanVar
from gui.pages.cutting.splitter import work
from gui.pages.cutting.splitter.clips import UNSET, FillBar, SplitClip, ts


def _fmt(seconds: float) -> str:
    m, s = divmod(max(0.0, seconds), 60)
    h, m = divmod(m, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:05.2f}" if h > 0 else f"{int(m):02d}:{s:05.2f}"


class MultiSplitterPage(Page):
    TOOL = ToolId.MANUAL_MULTI_SPLITTER
    accepted_kinds: ClassVar[tuple[str, ...]] = ("video",)

    rowsChanged = Signal()
    infoChanged = Signal()
    clipPlay = Signal(float, float)

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.file_path = ""
        self.duration = 0.0
        self.split_rows: list[SplitClip] = []
        self._info = t("splitter.no_file_loaded")
        self.src_row = FileBox(on_change=self._chosen)
        self.src_var = self.src_row.var
        self.preview = Preview()
        self._timeline = TimeRange(on_change=self._on_timeline_change)
        self.copy_mode = BooleanVar(True)
        self.fill_bar = FillBar(duration=self._duration, source=self._source, fill=self._fill)
        self._add_row()
        self.main_action = self._render_all

    def _duration(self) -> float:
        return self.duration

    def _source(self) -> str:
        return self.file_path

    # ── what the window asks (tabs/kit/contracts.py) ─────────────────────────
    def transport(self) -> TimeRange:
        return self._timeline

    def mark_in(self) -> None:
        self._timeline.mark_in()

    def mark_out(self) -> None:
        self._timeline.mark_out()

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        return {"add_clip": self._add_row, "equal_parts": self.fill_bar.fill_equal}

    # ── what the QML shows ──────────────────────────────────────────────────
    def _g_timeline(self) -> QObject:
        return self._timeline

    def _g_rows(self) -> list[QObject]:
        return list(self.split_rows)

    def _g_bands(self) -> list[dict[str, Any]]:
        bands: list[dict[str, Any]] = []
        for row in self.split_rows:
            times = row.seconds()
            if times is not None and times[1] > times[0]:
                bands.append({"start": times[0], "end": times[1], "label": str(row.number)})
        return bands

    def _g_info(self) -> str:
        return self._info

    def _g_fill(self) -> dict[str, QObject]:
        return {"parts": self.fill_bar.parts_var, "every": self.fill_bar.every_var}

    timeline = Property(QObject, _g_timeline, constant=True)  # type: ignore[assignment]
    rows = Property("QVariantList", _g_rows, notify=rowsChanged)  # type: ignore[assignment]
    bands = Property("QVariantList", _g_bands, notify=rowsChanged)  # type: ignore[assignment]
    info = Property(str, _g_info, notify=infoChanged)  # type: ignore[assignment]
    fillVars = Property("QVariantMap", _g_fill, constant=True)  # type: ignore[assignment]
    maxClips = Property(int, lambda _self: MAX_CLIPS, constant=True)  # type: ignore[assignment]

    @Slot()
    def addRow(self) -> None:
        self._add_row()

    @Slot(QObject)
    def removeRow(self, row: QObject) -> None:
        if isinstance(row, SplitClip):
            self._remove_row(row)

    @Slot(QObject)
    def fromTimeline(self, row: QObject) -> None:
        if isinstance(row, SplitClip):
            self._from_timeline(row)

    @Slot(QObject)
    def playRow(self, row: QObject) -> None:
        times = row.seconds() if isinstance(row, SplitClip) else None
        if times is not None and self.file_path:
            self.clipPlay.emit(*times)

    @Slot(str)
    def fill(self, how: str) -> None:
        {
            "equal": self.fill_bar.fill_equal,
            "every": self.fill_bar.fill_every,
            "chapters": self.fill_bar.fill_chapters,
            "clipboard": self.fill_bar.fill_clipboard,
        }[how]()

    @Slot(float, float)
    def streamRange(self, start: float, end: float) -> None:
        self.preview.play(seconds=max(0.1, end - start), loop=False)

    # ── the source and the timeline ─────────────────────────────────────────
    def _chosen(self, path: str) -> None:
        if os.path.normcase(path) != os.path.normcase(self.file_path):
            self.on_source_loaded(path)

    def on_source_loaded(self, p: str) -> None:
        """Browse, drag and drop and File > Open all come here."""
        self.file_path = p
        if self.src_var.get() != p:  # not when it came from the row itself
            self.src_var.set(p)
        info = ff.try_probe(p)
        self.duration = info.duration if info else 0.0
        self._timeline.set_duration(self.duration, fps_of(p))
        self._timeline.set_range(0, self.duration)
        self._say(
            t("splitter.p_duration_total", p=os.path.basename(p), duration=_fmt(self.duration))
        )
        self.preview.load(p, self.duration, 0.0)
        # A row nobody has edited yet covers the whole new video
        for r in self.split_rows:
            if (r.start.get(), r.end.get()) == UNSET:
                r.start.set(ts(0))
                r.end.set(ts(self.duration))
        self.rowsChanged.emit()

    def _say(self, text: str) -> None:
        self._info = text
        self.infoChanged.emit()

    def _on_timeline_change(self, start: float, end: float, playhead: float) -> None:
        self._say(
            t(
                "splitter.start_start_end_end_playhead_playhead",
                start=_fmt(start),
                end=_fmt(end),
                playhead=_fmt(playhead),
            )
        )
        if self.file_path:
            self.preview.show(playhead)

    # ── the list ────────────────────────────────────────────────────────────
    def _fill(self, ranges: Sequence[tuple[float, float]], names: Sequence[str] = ()) -> None:
        """Replace the list with *ranges* (start, end), each file named after
        its entry in *names* when there is one."""
        if self.duration <= 0:
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return
        self.split_rows = []
        for i, (a, b) in enumerate(ranges):
            self._add_row(a, b, notify=False)
            if i < len(names) and self.split_rows:
                self.split_rows[-1].suffix.set(suffix_for(i + 1, names[i]))
        self.rowsChanged.emit()

    def _add_row(
        self, start: float | None = None, end: float | None = None, *, notify: bool = True
    ) -> None:
        if len(self.split_rows) >= MAX_CLIPS:
            dialogs.showwarning(
                t("splitter.limit_reached_title"),
                t_or("splitter.at_most_n_clips", "At most {n} clips at a time.").format(
                    n=MAX_CLIPS
                ),
            )
            return
        if start is None or end is None:
            start, end = self._timeline.get_range() if self.duration > 0 else (0.0, 10.0)
        loaded = self.duration > 0
        times = (ts(start), ts(end)) if loaded else UNSET
        row = SplitClip(len(self.split_rows) + 1, *times)
        for var in (row.start, row.end):
            var.trace_add("write", lambda *_: self.rowsChanged.emit())
        self.split_rows.append(row)
        if notify:
            self.rowsChanged.emit()

    def _from_timeline(self, row: SplitClip) -> None:
        if self.duration <= 0:
            return
        a, b = self._timeline.get_range()
        row.start.set(ts(a))
        row.end.set(ts(b))

    def _remove_row(self, row: SplitClip) -> None:
        self.split_rows = [r for r in self.split_rows if r is not row]
        # Number the clips 1, 2, 3... again (and their suffixes, unless edited)
        for i, r in enumerate(self.split_rows, 1):
            r.number = i
            if re.fullmatch(r"_clip\d+", r.suffix.get()):
                r.suffix.set(f"_clip{i}")
        self.rowsChanged.emit()

    # ── the job ─────────────────────────────────────────────────────────────
    def _warn(self, key: str, fallback: str, **values: object) -> None:
        dialogs.showwarning(t("common.warning"), t_or(key, fallback).format(**values))

    def _clips(self, total: float, base: str, ext: str) -> list[work.Clip] | None:
        """(start, end, output) of every row; None (after saying why) when one is wrong."""
        jobs: list[work.Clip] = []
        seen: set[str] = set()
        for i, data in enumerate(self.split_rows, start=1):
            times = data.seconds()
            if times is None:
                self._warn("splitter.bad_time", t("splitter.clip_n_times_must_look_like_12"), n=i)
                return None
            ss, ee = times
            ee = min(ee, total) if total else ee
            if ee <= ss:
                self._warn("splitter.empty_range", t("splitter.clip_n_ends_before_it_starts"), n=i)
                return None
            out = f"{base}{data.suffix.get().strip() or f'_clip{i}'}{ext}"
            key = os.path.normcase(os.path.abspath(out))
            if key in seen:
                self._warn(
                    "splitter.duplicate_name", t("splitter.two_clips_would_both_be_saved_as"), p=out
                )
                return None
            seen.add(key)
            jobs.append((ss, ee, out))
        return jobs

    def _overwrite_or_rename(self, jobs: list[work.Clip]) -> list[work.Clip] | None:
        """Ask once when outputs exist: overwrite, new names, or stop (None)."""
        existing = [o for _, _, o in jobs if os.path.exists(o)]
        if not existing:
            return jobs
        ans = dialogs.askyesnocancel(
            t_or("splitter.exists_title", "Files already exist"),
            t("splitter.exists_msg").format(n=len(existing)),
        )
        if ans is None:
            return None
        return jobs if ans else [(a, b, outputs.unique_path(o)) for a, b, o in jobs]

    def _render_all(self) -> None:
        if not self.file_path:
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not self.split_rows:
            return
        info = ff.try_probe(self.file_path)
        base, src_ext = os.path.splitext(self.file_path)
        copy = bool(self.copy_mode.get())
        ext = src_ext if copy else ".mp4"
        jobs = self._clips(info.duration if info else 0.0, base, ext)
        jobs = self._overwrite_or_rename(jobs) if jobs is not None else None
        if jobs is None:
            return
        results: list[work.Result] = []

        def done(rc: int) -> None:
            if rc != -1:
                work.report(results)

        self._send_job(
            work.make_work(self.file_path, jobs, ext, copy, results),
            None,
            done,
            None,
            output=jobs[-1][2],
            inputs=[self.file_path],
            name="Multi-Splitter",
        )
