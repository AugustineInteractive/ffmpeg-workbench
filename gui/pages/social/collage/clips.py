"""The collage's clips: up to ``grid.MAX_CLIPS`` in order.  Adding reads each file
in the background (several at once, a small picture of each made too), so adding
a hundred clips never holds up the window; they join the list in the order they
were added.  Several can be selected to remove them or move them together; one
is dropped into any place, or two swap places, on the layout."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from functools import partial
from typing import Any

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from core import ffmpeg as ff
from core import grid, tasks
from core.drop_route import from_uri
from core.i18n import t
from core.ops.shared import frame_rate
from core.timecode import Timecode
from gui.kit import dialogs

logger = logging.getLogger("crossfader.collage")

#: files read side by side when many are added at once
READERS = 8
THUMB_W, THUMB_H = 240, 136


@dataclass(frozen=True, slots=True)
class Clip:
    """A clip added to the collage."""

    path: str
    name: str
    duration: float
    aspect: float
    has_audio: bool
    fps: str = "30"  # its frame rate, as FFmpeg writes it (the collage takes clip 1's)
    label: str = ""  # a name of its own, typed (else the file's name)
    thumb: str = ""  # a small picture of it (a PNG in the page's temp folder)

    @property
    def shown_name(self) -> str:
        """The name drawn on the collage."""
        return self.label or os.path.splitext(self.name)[0]


def read_clip(path: str, folder: str = "") -> Clip | None:
    """*path* as a clip (None: not a video), with a picture of it in *folder*.
    Runs programs: never on the UI thread."""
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
    return Clip(
        path,
        os.path.basename(path),
        dur,
        aspect,
        info.has_audio,
        frame_rate(info),
        thumb=_thumb(path, dur, folder),
    )


def _thumb(path: str, duration: float, folder: str) -> str:
    if not folder:
        return ""
    png = ff.grab_frame_png(path, min(1.0, duration / 3), width=THUMB_W, height=THUMB_H)
    if not png:
        return ""
    out = os.path.join(folder, f"{abs(hash(path)):x}.png")
    with open(out, "wb") as fh:
        fh.write(png)
    return out


def read_clips(paths: Sequence[str], folder: str = "") -> list[Clip | None]:
    """Each of *paths* as a clip, in order (several read side by side)."""
    if len(paths) <= 1:
        return [read_clip(p, folder) for p in paths]
    lanes = min(READERS, len(paths))
    jobs = [partial(_read_lane, paths[k::lanes], folder) for k in range(lanes)]
    done = tasks.run_all(jobs, name="collage-read")
    out: list[Clip | None] = [None] * len(paths)
    for k, lane in enumerate(done):
        out[k::lanes] = lane
    return out


def _read_lane(paths: Sequence[str], folder: str) -> list[Clip | None]:
    return [read_clip(p, folder) for p in paths]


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


def _local_path(url: Any) -> str:
    if hasattr(url, "isLocalFile") and url.isLocalFile():
        return str(url.toLocalFile())
    return from_uri(url.toString() if hasattr(url, "toString") else str(url))


@dataclass(slots=True)
class _Batch:
    """Files added together, being read (to go in at *at*: None for the end)."""

    paths: list[str]
    at: int | None = None
    clips: list[Clip | None] | None = None


class ClipList(QObject):
    """The clips.  *changed* is called whenever they change; *log* writes a line
    to the page's log; *folder()* is where the small pictures go."""

    page_part = True
    listChanged = Signal()

    def __init__(
        self,
        changed: Callable[[], object],
        log: Callable[[str], object],
        folder: Callable[[], str],
    ) -> None:
        super().__init__()
        self.slots: list[Clip] = []
        self.selected: list[int] = []
        self._changed, self._log, self._folder = changed, log, folder
        self._reading: list[_Batch] = []

    # ── Adding ────────────────────────────────────────────────────────
    def reading(self) -> int:
        """How many added files are still being read."""
        return sum(len(b.paths) for b in self._reading)

    def add(self, paths: Sequence[str], at: int | None = None) -> None:
        """Add *paths* (read in the background) at the end, or from place *at*; past
        ``grid.MAX_CLIPS`` the rest are refused, with a line in the log."""
        room = grid.MAX_CLIPS - len(self.slots) - self.reading()
        take = list(paths[: max(0, room)])
        if len(take) < len(paths):
            self._log(t("collage.at_most_max_clips_clips", max_clips=grid.MAX_CLIPS))
        if not take:
            return
        batch = _Batch(take, at)
        self._reading.append(batch)
        self.listChanged.emit()
        tasks.submit(
            partial(read_clips, take, self._folder()),
            on_done=partial(self._read, batch),
            on_error=partial(self._failed, batch),
            name="CollageRead",
        )

    @Slot()
    def add_dialog(self) -> None:
        self.add(dialogs.ask_open_many("video", title=t("collage.add_clips")))

    @Slot(int)
    def add_at(self, at: int) -> None:
        """Clips chosen for place *at* on the layout."""
        self.add(dialogs.ask_open_many("video", title=t("collage.add_clips")), at)

    @Slot("QVariantList", int, result=bool)
    def drop(self, urls: Sequence[Any], at: int) -> bool:
        """Files dropped on place *at* of the layout (-1: on the list or the page)."""
        paths = [p for p in (_local_path(u) for u in urls) if p and os.path.isfile(p)]
        self.add(paths, at if at >= 0 else None)
        return bool(paths)

    def _read(self, batch: _Batch, clips: list[Clip | None]) -> None:
        batch.clips = clips
        self._settle()

    def _failed(self, batch: _Batch, exc: BaseException) -> None:
        logger.error("reading clips failed", exc_info=exc)
        unread: list[Clip | None] = [None] * len(batch.paths)
        batch.clips = unread
        self._settle()

    def _settle(self) -> None:
        """Batches read so far join the list, in the order they were added."""
        while self._reading and self._reading[0].clips is not None:
            batch = self._reading.pop(0)
            new: list[Clip] = []
            for path, clip in zip(batch.paths, batch.clips or [], strict=True):
                if clip is None:
                    self._log(t("collage.path_no_video_skipped", path=os.path.basename(path)))
                else:
                    new.append(clip)
            at = len(self.slots) if batch.at is None else min(batch.at, len(self.slots))
            self.slots[at:at] = new
        self.refresh()

    # ── Changing the list ─────────────────────────────────────────────
    @Slot(int, bool)
    def select(self, row: int, add: bool = False) -> None:
        """Choose clip *row* (*add*: as well as those chosen already, or not)."""
        if add:
            self.selected = sorted(set(self.selected) ^ {row})
        else:
            self.selected = [row] if 0 <= row < len(self.slots) else []
        self.listChanged.emit()

    @Slot()
    def remove_selected(self) -> None:
        rows = set(self.selected)
        if rows:
            self.slots = [s for i, s in enumerate(self.slots) if i not in rows]
            self.selected = [min(min(rows), len(self.slots) - 1)] if self.slots else []
            self.refresh()

    @Slot(int)
    def remove(self, row: int) -> None:
        if 0 <= row < len(self.slots):
            self.selected = [row]
            self.remove_selected()

    @Slot(int)
    def move(self, step: int) -> None:
        """Move the selected clips one place up (*step* -1) or down (+1)."""
        rows = self.selected
        if not rows:
            return
        order = moved(len(self.slots), rows, step)
        if order == list(range(len(self.slots))):
            return
        self.slots = [self.slots[i] for i in order]
        self.selected = sorted(order.index(i) for i in rows)
        self.refresh()

    @Slot(int, int)
    def swap(self, a: int, b: int) -> None:
        """Clips *a* and *b* change places (one dragged onto the other's on the layout);
        onto an empty place, *a* goes last."""
        n = len(self.slots)
        if not 0 <= a < n or a == b or b < 0:
            return
        if b >= n:
            self.slots.append(self.slots.pop(a))
            self.selected = [n - 1]
        else:
            self.slots[a], self.slots[b] = self.slots[b], self.slots[a]
            self.selected = [b]
        self.refresh()

    @Slot(int, str)
    def rename(self, row: int, text: str) -> None:
        """Clip *row*'s own name (shown on the collage; empty: the file's)."""
        if 0 <= row < len(self.slots) and text.strip() != self.slots[row].label:
            self.slots[row] = replace(self.slots[row], label=text.strip())
            self.refresh()

    @Slot()
    def clear(self) -> None:
        """No clips (files still being read are dropped too)."""
        self.slots.clear()
        self.selected = []
        self._reading.clear()
        self.refresh()

    def refresh(self) -> None:
        self.selected = [r for r in self.selected if r < len(self.slots)]
        self.listChanged.emit()
        self._changed()

    # ── QML ───────────────────────────────────────────────────────────
    def _g_rows(self) -> list[dict[str, Any]]:
        return [
            {
                "index": i,
                "name": f"{s.name} ({s.label})" if s.label else s.name,
                "label": s.label,
                "shown": s.shown_name,
                "time": f"{Timecode.of(s.duration):.2}",
                "thumb": QUrl.fromLocalFile(s.thumb).toString() if s.thumb else "",
                "chosen": i in self.selected,
            }
            for i, s in enumerate(self.slots)
        ]

    def _g_count(self) -> str:
        text = t("collage.slots_clip_s", slots=len(self.slots))
        if self.reading():
            text += "  " + t("collage.reading_clips", count=self.reading())
        return text

    def _g_chosen(self) -> int:
        return self.selected[0] if len(self.selected) == 1 else -1

    rows = Property("QVariantList", _g_rows, notify=listChanged)  # type: ignore[assignment]
    countText = Property(str, _g_count, notify=listChanged)  # type: ignore[assignment]
    chosen = Property(int, _g_chosen, notify=listChanged)  # type: ignore[assignment]
