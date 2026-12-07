"""
tabs/social/collage/clips.py  -  The collage's clips: the "Video slots" box

Up to ``grid.MAX_CLIPS`` clips in order.  Adding reads each file in the
background (several at once), so adding a hundred clips never holds up the
window; they join the list in the order they were added.  Several rows can
be selected to remove them or move them together.
"""

from __future__ import annotations

import logging
import os
import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from functools import partial
from tkinter import simpledialog

from core import ffmpeg as ff
from core import grid, tasks
from core.i18n import t
from core.ops.shared import frame_rate
from core.scaling import px
from core.timecode import Timecode
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit import dialogs
from tabs.kit.tktyped import linked_scrollbar, selected_rows, view_top

logger = logging.getLogger("crossfader.collage")

#: files read side by side when many are added at once
READERS = 8


@dataclass(frozen=True, slots=True)
class Slot:
    """A clip added to the collage."""

    path: str
    name: str
    duration: float
    aspect: float
    has_audio: bool
    fps: str = "30"  # its frame rate, as FFmpeg writes it (the collage takes clip 1's)
    label: str = ""  # a name of its own, typed (else the file's name)

    @property
    def shown_name(self) -> str:
        """The name drawn on the collage."""
        return self.label or os.path.splitext(self.name)[0]


def read_clip(path: str) -> Slot | None:
    """*path* as a clip (None: not a video).  Runs a program: never on the UI thread."""
    info = ff.try_probe(path)
    if info is None or not info.has_video:
        return None
    v = info.require_video()
    w, h = v.display_size
    try:
        num, den = (int(x) for x in (v.sar or "1:1").split(":"))
        sar = num / den if num and den else 1.0
    except ValueError:
        sar = 1.0
    dur = v.duration if v.duration > 0.05 else info.duration
    aspect = (w * sar) / max(1, h)
    return Slot(path, os.path.basename(path), dur, aspect, info.has_audio, frame_rate(info))


def read_clips(paths: Sequence[str]) -> list[Slot | None]:
    """Each of *paths* as a clip, in order (several read side by side)."""
    if len(paths) <= 1:
        return [read_clip(p) for p in paths]
    lanes = min(READERS, len(paths))
    jobs = [partial(_read_lane, paths[k::lanes]) for k in range(lanes)]
    done = tasks.run_all(jobs, name="collage-read")
    out: list[Slot | None] = [None] * len(paths)
    for k, lane in enumerate(done):
        out[k::lanes] = lane
    return out


def _read_lane(paths: Sequence[str]) -> list[Slot | None]:
    return [read_clip(p) for p in paths]


def moved(count: int, rows: Sequence[int], step: int) -> list[int]:
    """The order of *count* rows after the selected *rows* move one place up
    (*step* -1) or down (+1) together; a row already at the end stays, and so
    do the selected rows behind it."""
    order = list(range(count))
    picked = set(rows)
    walk = range(count) if step < 0 else range(count - 1, -1, -1)
    for i in walk:
        j = i + step
        if i in picked and 0 <= j < count and j not in picked:
            order[i], order[j] = order[j], order[i]
            picked.discard(i)
            picked.add(j)
    return order


@dataclass(slots=True)
class _Batch:
    """Files added together, being read."""

    paths: list[str]
    clips: list[Slot | None] | None = None


class ClipList:
    """The "Video slots" box: buttons, the list and its count.  *changed* is
    called whenever the clips change; *log* writes a line to the page's log."""

    def __init__(
        self, page: tk.Misc, changed: Callable[[], object], log: Callable[[str], object]
    ) -> None:
        self.slots: list[Slot] = []
        self._changed, self._log = changed, log
        self._reading: list[_Batch] = []
        self._page = page
        box = tk.LabelFrame(
            page,
            text=f"  {t('collage.video_slots_section')}  ",
            padx=px(15),
            pady=px(6),
            font=(UI_FONT, 9, "bold"),
        )
        box.pack(fill="both", expand=True, padx=px(20), pady=px(4))
        bar = tk.Frame(box)
        bar.pack(fill="x", pady=px(0, 4))
        for text, cmd in (
            ("➕ " + t("collage.add_videos_button"), self.add_dialog),
            ("🗑 " + t("collage.remove_button"), self.remove_selected),
            ("⬆", partial(self.move, -1)),
            ("⬇", partial(self.move, 1)),
            (t("collage.clear_button"), self.clear),
        ):
            tk.Button(bar, text=text, relief="flat", cursor="hand2", command=cmd).pack(
                side="left", padx=px(2)
            )
        self.count = tk.Label(bar, text=t("collage.0_videos_loaded"), fg=CLR["fgdim"])
        self.count.pack(side="right", padx=px(8))
        list_f = tk.Frame(box)
        list_f.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(
            list_f,
            bg=CLR["console_bg"],
            fg=CLR["console_fg"],
            font=(MONO_FONT, 9),
            selectmode="extended",
            height=5,
            relief="flat",
            bd=0,
        )
        self.listbox.bind("<Double-Button-1>", lambda _e: self.rename())
        self.listbox.bind("<Delete>", lambda _e: self.remove_selected())
        bar_y = linked_scrollbar(list_f, self.listbox)
        self.listbox.pack(side="left", fill="both", expand=True)
        bar_y.pack(side="right", fill="y")

    # ── Adding ────────────────────────────────────────────────────────
    def reading(self) -> int:
        """How many added files are still being read."""
        return sum(len(b.paths) for b in self._reading)

    def add(self, paths: Sequence[str]) -> None:
        """Add *paths* (read in the background); past ``grid.MAX_CLIPS`` the
        rest are refused, with a line in the log."""
        room = grid.MAX_CLIPS - len(self.slots) - self.reading()
        take = list(paths[: max(0, room)])
        if len(take) < len(paths):
            self._log(t("collage.at_most_max_clips_clips", max_clips=grid.MAX_CLIPS))
        if not take:
            return
        batch = _Batch(take)
        self._reading.append(batch)
        self._show_count()
        tasks.submit(
            partial(read_clips, take),
            on_done=partial(self._read, batch),
            on_error=partial(self._failed, batch),
            name="CollageRead",
        )

    def add_dialog(self) -> None:
        self.add(dialogs.ask_open_many("video", title=t("collage.add_clips"), parent=self._page))

    def _read(self, batch: _Batch, clips: list[Slot | None]) -> None:
        batch.clips = clips
        self._settle()

    def _failed(self, batch: _Batch, exc: BaseException) -> None:
        logger.error("reading clips failed", exc_info=exc)
        unread: list[Slot | None] = [None] * len(batch.paths)
        batch.clips = unread
        self._settle()

    def _settle(self) -> None:
        """Batches read so far join the list, in the order they were added."""
        if not self._reading or not self.listbox.winfo_exists():
            return
        while self._reading and self._reading[0].clips is not None:
            batch = self._reading.pop(0)
            for path, clip in zip(batch.paths, batch.clips or [], strict=True):
                if clip is None:
                    self._log(t("collage.path_no_video_skipped", path=os.path.basename(path)))
                else:
                    self.slots.append(clip)
        self.refresh()

    # ── Changing the list ─────────────────────────────────────────────
    def remove_selected(self) -> None:
        rows = set(selected_rows(self.listbox))
        if rows:
            self.slots = [s for i, s in enumerate(self.slots) if i not in rows]
            self.refresh()
            if self.slots:
                self._select([min(min(rows), len(self.slots) - 1)])

    def move(self, step: int) -> None:
        """Move the selected clips one place up (*step* -1) or down (+1)."""
        rows = selected_rows(self.listbox)
        if not rows:
            return
        order = moved(len(self.slots), rows, step)
        if order == list(range(len(self.slots))):
            return
        self.slots = [self.slots[i] for i in order]
        self.refresh()
        self._select([order.index(i) for i in rows])

    def rename(self) -> None:
        """Type the selected clip's own name (shown on the collage)."""
        rows = selected_rows(self.listbox)
        if not rows:
            return
        slot = self.slots[rows[0]]
        text = simpledialog.askstring(
            t("collage.clip_name"),
            t("collage.name_shown_on_the_collage"),
            initialvalue=slot.shown_name,
            parent=self._page,
        )
        if text is not None:
            self.slots[rows[0]] = replace(slot, label=text.strip())
            self.refresh()
            self._select([rows[0]])

    def clear(self) -> None:
        """No clips (files still being read are dropped too)."""
        self.slots.clear()
        self._reading.clear()
        self.refresh()

    # ── Showing it ────────────────────────────────────────────────────
    def refresh(self) -> None:
        """Fill the list again, keeping where it was scrolled to."""
        top = view_top(self.listbox)
        self.listbox.delete(0, "end")
        rows = [self._line(i, s) for i, s in enumerate(self.slots)]
        if rows:
            self.listbox.insert("end", *rows)
        self.listbox.yview_moveto(top)
        self._show_count()
        self._changed()

    @staticmethod
    def _line(i: int, s: Slot) -> str:
        name = f"{s.name} ({s.label})" if s.label else s.name
        return f"  #{i + 1:<3d}  {name:<40s}  {Timecode.of(s.duration):.2}"

    def _show_count(self) -> None:
        text = t("collage.slots_clip_s", slots=len(self.slots))
        if self.reading():
            text += "  " + t("collage.reading_clips", count=self.reading())
        self.count.config(text=text)

    def _select(self, rows: Sequence[int]) -> None:
        self.listbox.selection_clear(0, "end")
        for r in rows:
            self.listbox.selection_set(r)
        if rows:
            self.listbox.see(rows[0])
