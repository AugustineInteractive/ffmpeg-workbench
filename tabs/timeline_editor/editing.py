"""Timeline Editor: editing - the media bin, placing clips, text, split, delete, ripple
delete, close gaps, copy and paste, tracks and zoom."""

from __future__ import annotations

import contextlib
import os
from collections.abc import Callable
from tkinter import messagebox

from core import ffmpeg as ff
from core import tasks
from core import timeline as tl
from core.i18n import t, t_or
from core.scaling import px
from tabs.kit import dialogs
from tabs.kit.timeline_canvas import FITS, HEADER_W
from tabs.kit.tktyped import selected_rows
from tabs.timeline_editor.history import HistoryPart
from tabs.timeline_editor.shared import SIZES, clock


class EditingPart(HistoryPart):
    """Timeline Editor: editing - the media bin, placing clips, text, split, delete, ripple"""

    def refresh(self) -> None:
        """Redraw the tracks, the chosen clip's settings and the preview."""
        self.canvas.redraw()
        self._show_selected()
        self.schedule_frame()

    def _show_selected(self) -> None:
        sel = self.canvas.selected
        if sel is None:
            self.inspector.show(None, None)
            return
        try:
            track, clip = self.project.find(sel)
        except KeyError:
            self.inspector.show(None, None)
            return
        self.inspector.show(track, clip)

    def _canvas_changed(self, what: str) -> None:
        self.time_lbl.config(text=clock(self.canvas.playhead))
        if what == "select":
            self._show_selected()
        if what in ("edit", "playhead", "select"):
            self.schedule_frame()
        if what == "edit":
            self._edited()

    def edit_clip(self, change: Callable[[tl.Clip], object]) -> None:
        """Apply *change* to the chosen clip, with an undo step."""
        sel = self.canvas.selected
        if sel is None:
            return
        self._snapshot()
        _track, clip = self.project.find(sel)
        change(clip)
        self.project.sort()
        self.canvas.redraw()
        self.schedule_frame()

    def _format_changed(self) -> None:
        self._snapshot()
        self.project.width, self.project.height = SIZES.get(self.size_var.get(), (1920, 1080))
        self.project.fps = float(self.fps_var.get() or 30)
        self.schedule_frame()

    def add_media(self) -> None:
        for p in dialogs.askopenfilenames(title=t_or("timeline.add_media", "+ Add media…")):
            self.add_to_bin(p)

    def add_to_bin(self, path: str) -> None:
        if path not in self.media:
            self.media.append(path)
            self.bin.insert("end", os.path.basename(path))
            self.bin.selection_clear(0, "end")
            self.bin.selection_set("end")

    def place_selected(self, kind: str) -> None:
        rows = selected_rows(self.bin)
        if rows:
            self.place_later(self.media[rows[0]], kind)

    def place_later(self, path: str, kind: str) -> None:
        """:meth:`place`, with the file read in the background (never on the UI thread)."""
        tasks.submit(
            lambda: ff.try_probe(path),
            on_done=lambda info: self._probed(path, kind, info),
            name="TimelineProbe",
        )

    def _probed(self, path: str, kind: str, info: ff.MediaInfo | None) -> None:
        if info is None:
            messagebox.showwarning(t("common.warning"), t("common.no_input"), parent=self)
            return
        self.place(path, kind, info)

    def place(self, path: str, kind: str, info: ff.MediaInfo | None = None) -> tl.Clip | None:
        """Put *path* on the first track of *kind*: the end of the main track,
        or at the playhead on an overlay or music track."""
        info = info or ff.try_probe(path)
        if info is None:
            messagebox.showwarning(t("common.warning"), t("common.no_input"), parent=self)
            return None
        track = next((tr for tr in self.project.tracks if tr.kind == kind), None)
        if track is None:
            return None
        start = (
            max((c.end for c in track.clips), default=0.0)
            if kind == "main"
            else self.canvas.playhead
        )
        clip = tl.clip_for(path, info, start, kind="audio" if kind == "audio" else "")
        if kind == "audio" and info.has_video and not info.has_audio:
            return None
        self._snapshot()
        track.clips.append(clip)
        self.project.sort()
        self.canvas.selected = clip.id
        self.refresh()
        return clip

    def take_clips(self, src: str, ranges: list[tuple[float, float]]) -> None:
        """Parts of *src* one after another at the end of the main track
        (sent by Auto Highlights; tabs/kit/contracts.py TakesClips)."""
        tasks.submit(
            lambda: ff.try_probe(src),
            on_done=lambda info: self._add_clips(src, ranges, info),
            name="TimelineProbe",
        )

    def _add_clips(
        self, src: str, ranges: list[tuple[float, float]], info: ff.MediaInfo | None
    ) -> None:
        main = next((tr for tr in self.project.tracks if tr.kind == "main"), None)
        if info is None or main is None or not ranges:
            return
        self.add_to_bin(src)
        self._snapshot()
        at = max((c.end for c in main.clips), default=0.0)
        for a, b in ranges:
            clip = tl.clip_for(src, info, at)
            clip.src_in, clip.src_out = a, b
            main.clips.append(clip)
            at = clip.end
        self.project.sort()
        self.refresh()

    def add_text(self) -> tl.Clip | None:
        track = next((tr for tr in self.project.tracks if tr.kind == "text"), None)
        if track is None:
            return None
        self._snapshot()
        clip = tl.Clip(
            "text", self.canvas.playhead, text=t_or("timeline.your_title", "Your title"), length=3.0
        )
        clip.y = 80.0
        track.clips.append(clip)
        self.project.sort()
        self.canvas.selected = clip.id
        self.refresh()
        return clip

    def split(self) -> None:
        sel = self.canvas.selected
        if sel is None:
            return
        self._snapshot()
        second = self.project.split(sel, self.canvas.playhead)
        if second is None:
            self._undo.pop()
            return
        self.canvas.selected = second.id
        self.refresh()

    def delete(self) -> None:
        sel = self.canvas.selected
        if sel is None:
            return
        self._snapshot()
        self.project.remove(sel)
        self.canvas.selected = None
        self.refresh()

    def ripple_delete(self) -> None:
        """Delete the chosen clip and pull the rest of its track back into its place."""
        sel = self.canvas.selected
        if sel is None:
            return
        self._snapshot()
        self.project.ripple_remove(sel)
        self.canvas.selected = None
        self.refresh()

    def close_gaps(self) -> None:
        """The chosen clip's track (else the main one) without gaps between clips."""
        sel = self.canvas.selected
        try:
            track = self.project.find(sel)[0] if sel else None
        except KeyError:
            track = None
        track = track or next((tr for tr in self.project.tracks if tr.kind == "main"), None)
        if track is None or not track.clips:
            return
        self._snapshot()
        self.project.close_gaps(track.id)
        self.refresh()

    def copy(self) -> None:
        sel = self.canvas.selected
        if sel is not None:
            with contextlib.suppress(KeyError):
                self._clipboard = self.project.find(sel)[1]

    def paste(self) -> tl.Clip | None:
        """The copied clip at the playhead: on the chosen clip's track when it fits
        there, else on the first track it fits."""
        clip = self._clipboard
        if clip is None:
            return None
        fits = FITS.get(clip.kind, ())
        sel = self.canvas.selected
        here = None
        if sel is not None:
            with contextlib.suppress(KeyError):
                here = self.project.find(sel)[0]
        track = here if here is not None and here.kind in fits else None
        track = track or next((tr for tr in self.project.tracks if tr.kind in fits), None)
        if track is None:
            return None
        self._snapshot()
        copy = self.project.insert_copy(clip, track.id, self.canvas.playhead)
        self.canvas.selected = copy.id
        self.refresh()
        return copy

    def duplicate(self) -> tl.Clip | None:
        sel = self.canvas.selected
        if sel is None:
            return None
        self._snapshot()
        copy = self.project.duplicate(sel)
        self.canvas.selected = copy.id
        self.refresh()
        return copy

    def detach_audio(self) -> tl.Clip | None:
        """The chosen video clip's sound as its own clip on the music track."""
        sel = self.canvas.selected
        if sel is None:
            return None
        self._snapshot()
        sound = self.project.detach_audio(sel)
        if sound is None:
            self._undo.pop()
            self.bell()
            return None
        self.refresh()
        return sound

    def add_track(self, kind: str) -> tl.Track:
        self._snapshot()
        track = self.project.add_track(kind)
        self.refresh()
        return track

    def zoom_fit(self) -> None:
        """The whole project across the width of the tracks."""
        room = self.canvas.winfo_width() - px(HEADER_W) - px(30)
        if self.project.duration > 0 and room > 50:
            self.canvas.set_zoom(room / self.project.duration)
