"""
tab_multisplitter.py  ─  Manual Multi-Splitter
Extract multiple different segments from a single video into separate files.
"""

from __future__ import annotations

import os
import re
import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from tkinter import messagebox

from core import ffmpeg as ff
from core import outputs
from core.hardware import get_video_duration
from core.i18n import t, t_or
from core.ops.splitter import (
    MAX_CLIPS,
    Cue,
    chapter_clips,
    clip_command,
    cue_clips,
    cue_marks,
    equal_parts,
    every,
    suffix_for,
)
from core.queue_manager import Hooks, TaskContext
from core.scaling import px
from core.timecode import Timecode
from tabs import common, framestep
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, BaseTab, VideoTimeline, add_tooltip
from tabs.kit.contracts import Transport
from tabs.widgets import FileRow, open_folder_button, scroll_body


def _ts(seconds: float) -> str:
    """HH:MM:SS.mmm - exact enough for any frame."""
    return f"{Timecode.of(seconds):H.3}"


def _fmt(seconds: float) -> str:
    if seconds < 0:
        seconds = 0
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{int(h):02d}:{int(m):02d}:{s:05.2f}"
    return f"{int(m):02d}:{s:05.2f}"


def _copy_start(path: str, at: float) -> float:
    """Where a copied clip starts: the keyframe at or before *at*."""
    from core.ops.trim import keyframe_at_or_before

    k = keyframe_at_or_before(path, at)
    return at if k is None else k


@dataclass(eq=False)
class _SplitRow:
    """One clip to cut out: its row, times, file-name suffix and number label."""

    frame: tk.Frame
    start: tk.StringVar
    end: tk.StringVar
    suffix: tk.StringVar
    label: tk.Label

    @classmethod
    def make(
        cls,
        rows: tk.Misc,
        idx: int,
        times: tuple[str, str],
        *,
        from_timeline: Callable[[tk.StringVar, tk.StringVar], object],
        remove: Callable[[tk.Frame], object],
    ) -> _SplitRow:
        """Clip *idx*'s row at the end of *rows*, starting at *times* (start, end)."""
        row = tk.Frame(rows, bg=CLR["bg"])
        row.pack(fill="x", pady=px(4))

        num = tk.Label(
            row, text=t("splitter.clip_idx", idx=idx), bg=CLR["bg"], fg=CLR["accent"], width=6
        )
        num.pack(side="left")

        tk.Label(row, text=t("splitter.start_label"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left", padx=px(10, 2)
        )
        start_var = tk.StringVar(value=times[0])
        tk.Entry(
            row, textvariable=start_var, width=13, bg=CLR["input_bg"], fg=CLR["input_fg"]
        ).pack(side="left")

        tk.Label(row, text=t("splitter.end_label"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left", padx=px(10, 2)
        )
        end_var = tk.StringVar(value=times[1])
        tk.Entry(row, textvariable=end_var, width=13, bg=CLR["input_bg"], fg=CLR["input_fg"]).pack(
            side="left"
        )

        tk.Label(row, text=t("splitter.suffix_label"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left", padx=px(10, 2)
        )
        suffix_var = tk.StringVar(value=f"_clip{idx}")
        tk.Entry(
            row, textvariable=suffix_var, width=15, bg=CLR["input_bg"], fg=CLR["input_fg"]
        ).pack(side="left")

        use = tk.Button(
            row,
            text=t("splitter.from_timeline"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            relief="flat",
            command=lambda a=start_var, b=end_var: from_timeline(a, b),
        )
        use.pack(side="left", padx=px(8, 0))
        add_tooltip(use, t("splitter.set_this_clip_to_the_range_selected"))

        btn_rm = tk.Button(
            row, text="❌", bg=CLR["bg"], fg=CLR["red"], command=lambda r=row: remove(r)
        )
        btn_rm.pack(side="left", padx=px(10))
        return cls(row, start_var, end_var, suffix_var, num)


class FillBar:
    """Fill the list in one go: equal parts, a part every N seconds, a clip per
    chapter of the video, or a clip per time in a list copied to the clipboard.
    *fill(ranges, names)* replaces the list."""

    def __init__(
        self,
        bar: tk.Frame,
        box: tk.Misc,
        *,
        duration: Callable[[], float],
        source: Callable[[], str],
        fill: Callable[[Sequence[tuple[float, float]], Sequence[str]], object],
    ) -> None:
        self._bar, self._duration, self._source, self._fill = bar, duration, source, fill
        tk.Label(
            bar, text=t_or("splitter.fill_with", "Fill with:"), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left", padx=px(16, 4))
        self.parts_var = tk.StringVar(value="4")
        tk.Entry(bar, textvariable=self.parts_var, width=4).pack(side="left")
        self._button(bar, t_or("splitter.equal_parts", "equal parts"), self.fill_equal)
        tk.Label(
            bar, text=t_or("splitter.or_every", "or one every"), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left", padx=px(8, 4))
        self.every_var = tk.StringVar(value="60")
        tk.Entry(bar, textvariable=self.every_var, width=5).pack(side="left")
        self._button(bar, t_or("splitter.seconds_fill", "seconds"), self.fill_every)
        cues = tk.Frame(box, bg=CLR["bg"])
        cues.pack(fill="x", pady=px(0, 10))
        tk.Label(cues, text=t("splitter.or_a_clip_per"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left"
        )
        self._button(cues, t("splitter.from_chapters"), self.fill_chapters)
        paste = self._button(cues, t("splitter.from_clipboard"), self.fill_clipboard)
        add_tooltip(paste, t("splitter.from_clipboard_tip"))

    @staticmethod
    def _button(row: tk.Misc, text: str, command: Callable[[], object]) -> tk.Button:
        btn = tk.Button(row, text=text, command=command, bg=CLR["panel"], fg=CLR["fg"])
        btn.pack(side="left", padx=px(4))
        return btn

    def _warn(self, text: str) -> None:
        messagebox.showwarning(t("common.warning"), text, parent=self._bar)

    def fill_equal(self) -> None:
        try:
            parts = int(
                common.number(self.parts_var.get(), t_or("splitter.parts", "Parts"), 1, MAX_CLIPS)
            )
        except ValueError as exc:
            self._warn(str(exc))
            return
        self._fill(equal_parts(self._duration(), parts), ())

    def fill_every(self) -> None:
        try:
            seconds = common.number(
                self.every_var.get(), t_or("splitter.seconds", "Seconds"), 0.1, 1e6
            )
            ranges = every(self._duration(), seconds)
        except ValueError as exc:
            self._warn(str(exc))
            return
        self._fill(ranges, ())

    def _fill_cues(self, cues: Sequence[Cue]) -> None:
        if len(cues) > MAX_CLIPS:
            self._warn(t("splitter.too_many_cues", n=len(cues), max=MAX_CLIPS))
            return
        self._fill([(a, b) for a, b, _title in cues], [title for _a, _b, title in cues])

    def fill_chapters(self) -> None:
        """A clip per chapter, named after it."""
        info = ff.try_probe(self._source()) if self._source() else None
        if info is None:
            self._warn(t("common.no_input"))
            return
        cues = chapter_clips(info.chapters, self._duration())
        if not cues:
            self._warn(t("splitter.no_chapters"))
            return
        self._fill_cues(cues)

    def fill_clipboard(self) -> None:
        """A clip from each time in a list on the clipboard ("0:00 Intro") to the next."""
        try:
            text = self._bar.clipboard_get()
        except tk.TclError:
            text = ""
        cues = cue_clips(cue_marks(text), self._duration())
        if not cues:
            self._warn(t("splitter.no_times_on_clipboard"))
            return
        self._fill_cues(cues)


class MultiSplitterTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.file_path = ""
        self.duration = 0.0
        self.split_rows: list[_SplitRow] = []
        self._build_ui()

    # ── Contracts (tabs/kit/contracts.py): the playhead is the timeline's ──
    def transport(self) -> Transport | None:
        return self._timeline

    def mark_in(self) -> None:
        self._timeline.mark_in()

    def mark_out(self) -> None:
        self._timeline.mark_out()

    def _build_ui(self) -> None:
        self.make_header(self, t("tab.manual_multi_splitter"), t("splitter.subtitle"), icon="✂️")

        # Source File
        self.src_row = FileRow(self, t("common.source_video"), on_change=self.load_file)
        self.src_row.pack(fill="x", padx=px(20), pady=px(10))
        self.src_var = self.src_row.var
        self._build_timeline()
        self._build_splits()
        self._build_output()

    def _build_timeline(self) -> None:
        """The timeline to pick the parts on."""
        # Timeline
        tl_frame = tk.LabelFrame(
            self,
            text=t_or("splitter.timeline_section", "Timeline"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            padx=px(10),
            pady=px(6),
        )
        tl_frame.pack(fill="x", padx=px(20), pady=px(6, 2))
        self._timeline = VideoTimeline(
            tl_frame, on_change=self._on_timeline_change, height=90, show_handles=True
        )
        self._timeline.pack(fill="x", padx=px(4), pady=px(4))
        self._tl_info = tk.Label(
            tl_frame,
            text=t("splitter.no_file_loaded"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            font=(MONO_FONT, 9),
        )
        self._tl_info.pack(anchor="w", padx=px(4))
        tk.Label(
            tl_frame,
            text=t("splitter.drag_the_green_red_handles_to_a"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(anchor="w", padx=px(4))

    def _build_splits(self) -> None:
        """Copy or re-encode, and the list of parts (one to start with)."""
        # Options
        opt_f = tk.Frame(self, bg=CLR["bg"])
        opt_f.pack(fill="x", padx=px(20), pady=px(5))
        self.copy_mode = tk.BooleanVar(value=True)
        tk.Checkbutton(
            opt_f,
            text=t("splitter.stream_copy_checkbox"),
            variable=self.copy_mode,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["panel"],
        ).pack(side="left")

        # Splits Container
        self.splits_container = tk.LabelFrame(
            self,
            text=t_or("splitter.clips_up_to_n", "Clips (up to {n})").format(n=MAX_CLIPS),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            padx=px(10),
            pady=px(10),
        )
        self.splits_container.pack(fill="both", expand=True, padx=px(20), pady=px(10))

        btn_f = tk.Frame(self.splits_container, bg=CLR["bg"])
        btn_f.pack(fill="x", pady=px(0, 10))
        tk.Button(
            btn_f,
            text=t("splitter.add_split_button"),
            command=self._add_row,
            bg=CLR["panel"],
            fg=CLR["fg"],
        ).pack(side="left")
        self.fill_bar = FillBar(
            btn_f,
            self.splits_container,
            duration=lambda: self.duration,
            source=lambda: self.file_path,
            fill=self._fill,
        )

        self.rows_frame = scroll_body(self.splits_container, height=230)

        # Add first row by default
        self._add_row()

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py; tabs/kit/contracts.py HasHotkeys)."""
        return {
            "add_clip": self._add_row,
            "equal_parts": self.fill_bar.fill_equal,
        }

    def _fill(self, ranges: Sequence[tuple[float, float]], names: Sequence[str] = ()) -> None:
        """Replace the list with *ranges* (start, end), each file named after
        its entry in *names* when there is one."""
        if self.duration <= 0:
            messagebox.showwarning(t("common.warning"), t("common.no_input"), parent=self)
            return
        for r in list(self.split_rows):
            r.frame.destroy()
        self.split_rows = []
        for i, (a, b) in enumerate(ranges):
            self._add_row(a, b)
            if i < len(names) and self.split_rows:
                self.split_rows[-1].suffix.set(suffix_for(i + 1, names[i]))

    def _build_output(self) -> None:
        """The button and the log."""
        # Render Button & Console
        self.btn_render = self.make_render_btn(
            self, t("splitter.batch_extract_button"), self._render_all
        )
        self.btn_render.pack(pady=px(10, 4))
        open_folder_button(self, self.last_output).pack(pady=px(0, 6))
        self.console = self.make_console_block(
            self, height=8, bg=CLR["bg"], padx=px(20), pady=px(4)
        )

    def on_source_loaded(self, p: str) -> None:
        """Browse, drag and drop and File > Open all come here."""
        self.file_path = p
        if self.src_var.get() != p:  # not when it came from the row itself
            self.src_var.set(p)
        self.duration = get_video_duration(p)
        self._timeline.set_duration(self.duration, framestep.fps_of(p))
        self._timeline.set_range(0, self.duration)
        self._tl_info.config(
            text=t("splitter.p_duration_total", p=os.path.basename(p), duration=_fmt(self.duration))
        )
        # A row nobody has edited yet covers the whole new video
        for r in self.split_rows:
            if (r.start.get(), r.end.get()) == ("00:00:00", "00:00:10"):
                r.start.set(_ts(0))
                r.end.set(_ts(self.duration))

    def _on_timeline_change(self, start: float, end: float, playhead: float) -> None:
        self._tl_info.config(
            text=t(
                "splitter.start_start_end_end_playhead_playhead",
                start=_fmt(start),
                end=_fmt(end),
                playhead=_fmt(playhead),
            )
        )

    def _add_row(self, start: float | None = None, end: float | None = None) -> None:
        if len(self.split_rows) >= MAX_CLIPS:
            messagebox.showwarning(
                t("splitter.limit_reached_title"),
                t_or("splitter.at_most_n_clips", "At most {n} clips at a time.").format(
                    n=MAX_CLIPS
                ),
            )
            return

        idx = len(self.split_rows) + 1
        if start is None or end is None:
            start, end = self._timeline.get_range() if self.duration > 0 else (0.0, 10.0)
        loaded = self.duration > 0
        self.split_rows.append(
            _SplitRow.make(
                self.rows_frame,
                idx,
                (_ts(start) if loaded else "00:00:00", _ts(end) if loaded else "00:00:10"),
                from_timeline=self._from_timeline,
                remove=self._remove_row,
            )
        )

    def _from_timeline(self, start_var: tk.StringVar, end_var: tk.StringVar) -> None:
        if self.duration <= 0:
            return
        a, b = self._timeline.get_range()
        start_var.set(_ts(a))
        end_var.set(_ts(b))

    def _remove_row(self, row_frame: tk.Frame) -> None:
        row_frame.destroy()
        self.split_rows = [r for r in self.split_rows if r.frame != row_frame]
        # Number the clips 1, 2, 3... again (and their suffixes, unless edited)
        for i, r in enumerate(self.split_rows, 1):
            r.label.config(text=t("splitter.clip_i", i=i))
            if re.fullmatch(r"_clip\d+", r.suffix.get()):
                r.suffix.set(f"_clip{i}")

    def _warn(self, key: str, fallback: str, **values: object) -> None:
        messagebox.showwarning(
            t("common.warning"), t_or(key, fallback).format(**values), parent=self
        )

    def _clips(self, total: float, base: str, ext: str) -> list[tuple[float, float, str]] | None:
        """(start, end, output) of every row; None (after saying why) when one is wrong."""
        jobs: list[tuple[float, float, str]] = []
        seen: set[str] = set()
        for i, data in enumerate(self.split_rows, start=1):
            try:
                ss, ee = ff.parse_time(data.start.get()), ff.parse_time(data.end.get())
            except ValueError:
                self._warn(
                    "splitter.bad_time",
                    t("splitter.clip_n_times_must_look_like_12"),
                    n=i,
                )
                return None
            ee = min(ee, total) if total else ee
            if ee <= ss:
                self._warn("splitter.empty_range", t("splitter.clip_n_ends_before_it_starts"), n=i)
                return None
            out = f"{base}{data.suffix.get().strip() or f'_clip{i}'}{ext}"
            key = os.path.normcase(os.path.abspath(out))
            if key in seen:
                self._warn(
                    "splitter.duplicate_name",
                    t("splitter.two_clips_would_both_be_saved_as"),
                    p=out,
                )
                return None
            seen.add(key)
            jobs.append((ss, ee, out))
        return jobs

    def _overwrite_or_rename(
        self, jobs: list[tuple[float, float, str]]
    ) -> list[tuple[float, float, str]] | None:
        """Ask once when outputs exist: overwrite, new names, or stop (None)."""
        existing = [o for _, _, o in jobs if os.path.exists(o)]
        if not existing:
            return jobs
        ans = messagebox.askyesnocancel(
            t_or("splitter.exists_title", "Files already exist"),
            t_or(
                "splitter.exists_msg",
                "{n} of the output files already exist.\n\nYes = overwrite them\nNo = save with new names\nCancel = stop",
            ).format(n=len(existing)),
            parent=self,
        )
        if ans is None:
            return None
        return jobs if ans else [(a, b, outputs.unique_path(o)) for a, b, o in jobs]

    def _report(self, results: list[tuple[str, str | None]]) -> None:
        ok = [o for o, e in results if e is None]
        bad = [(o, e) for o, e in results if e is not None]
        if not bad:
            names = "\n".join(os.path.basename(o) for o in ok)
            messagebox.showinfo(
                t("msg.done_title"), t("msg.batch_split_done") + "\n\n" + names, parent=self
            )
            return
        head = t_or("splitter.partial", "{ok} clip(s) saved, {bad} failed:").format(
            ok=len(ok), bad=len(bad)
        )
        lines = "\n".join(f"{os.path.basename(o)}: {e.splitlines()[-1]}" for o, e in bad)
        messagebox.showwarning(t("msg.done_title"), head + "\n\n" + lines, parent=self)

    def _render_all(self) -> None:
        if not self.file_path:
            messagebox.showwarning(t("common.warning"), t("common.no_input"), parent=self)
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
        src = self.file_path
        results: list[tuple[str, str | None]] = []

        def work(
            progress_cb: Callable[[str], None], cancel_fn: Callable[[], bool], ctx: TaskContext
        ) -> int:
            n = len(jobs)
            for i, (ss, ee, out) in enumerate(jobs):
                if cancel_fn():
                    return -1
                key = _copy_start(src, ss) if copy else None
                cmd, seconds = clip_command(src, ss, ee, ext, keyframe=key)
                part = os.path.splitext(out)[0] + ".part" + os.path.splitext(out)[1]
                progress_cb(
                    f"\u25b6 {i + 1}/{n}: {ff.format_time(ss)} \u2013 {ff.format_time(ee)} \u2192 {os.path.basename(out)}"
                )
                res = ctx.span(i / n, (i + 1) / n).run([*cmd, part], duration=seconds, check=False)
                if (
                    res.ok
                    and not res.cancelled
                    and os.path.exists(part)
                    and os.path.getsize(part) > 0
                ):
                    os.replace(part, out)
                    results.append((out, None))
                    continue
                if os.path.exists(part):
                    os.remove(part)
                if res.cancelled:
                    return -1
                results.append((out, res.error_summary))
            return 0 if all(err is None for _, err in results) else 1

        label = self.btn_render.cget("text")
        self.btn_render.config(state="disabled")

        def done(_task_id: str, rc: int) -> None:
            self.btn_render.config(state="normal", text=label)
            if rc != -1:
                self._report(results)

        self.enqueue_render(
            "Multi-Splitter",
            "",
            work=work,
            inputs=[src],
            hooks=Hooks(
                on_progress=lambda _tid, line: self.log(self.console, line), on_complete=done
            ),
        )
