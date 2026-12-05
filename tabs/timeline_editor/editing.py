"""Timeline Editor: editing - the media bin, placing clips, text, split, delete,
ripple delete, close gaps, copy and paste, tracks and zoom."""

from __future__ import annotations

import contextlib
import os
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox

from core import ffmpeg as ff
from core import tasks
from core import timeline as tl
from core.i18n import t, t_or
from core.scaling import px
from tabs.kit import dialogs
from tabs.kit.timeline_canvas import FITS, HEADER_W, TimelineCanvas
from tabs.kit.timeline_inspector import ClipInspector
from tabs.kit.tktyped import selected_rows
from tabs.timeline_editor.playback import Playback
from tabs.timeline_editor.session import Session
from tabs.timeline_editor.shared import SIZES, clock


class Edits:
    """Every edit, each one undoable (*session* keeps the steps); the media bin
    (*media* its files, *bin* its list) and the picture settings (*picture*)."""

    def __init__(
        self,
        page: tk.Misc,
        session: Session,
        player: Playback,
        *,
        media: list[str],
        picture: tuple[tk.StringVar, tk.StringVar],
    ) -> None:
        self._page = page
        self._session = session
        self._player = player
        self.media = media
        self._size, self._fps = picture
        self.clipboard: tl.Clip | None = None
        self.bin: tk.Listbox | None = None  # the widgets, attached once made
        self.canvas: TimelineCanvas | None = None
        self.inspector: ClipInspector | None = None
        self.time_lbl: tk.Label | None = None

    @property
    def tracks(self) -> TimelineCanvas:
        assert self.canvas is not None, "the tracks are made with the page"
        return self.canvas

    @property
    def _inspector(self) -> ClipInspector:
        assert self.inspector is not None
        return self.inspector

    @property
    def _bin(self) -> tk.Listbox:
        assert self.bin is not None
        return self.bin

    @property
    def _time_lbl(self) -> tk.Label:
        assert self.time_lbl is not None
        return self.time_lbl

    def refresh(self) -> None:
        """Redraw the tracks, the chosen clip's settings and the preview."""
        self.tracks.redraw()
        self._show_selected()
        self._player.schedule_frame()

    def _show_selected(self) -> None:
        sel = self.tracks.selected
        if sel is None:
            self._inspector.show(None, None)
            return
        try:
            track, clip = self._session.project.find(sel)
        except KeyError:
            self._inspector.show(None, None)
            return
        self._inspector.show(track, clip)

    def canvas_changed(self, what: str) -> None:
        self._time_lbl.config(text=clock(self.tracks.playhead))
        if what == "select":
            self._show_selected()
        if what in ("edit", "playhead", "select"):
            self._player.schedule_frame()
        if what == "edit":
            self._session.edited()

    def edit_clip(self, change: Callable[[tl.Clip], object]) -> None:
        """Apply *change* to the chosen clip, with an undo step."""
        sel = self.tracks.selected
        if sel is None:
            return
        self._session.snapshot()
        _track, clip = self._session.project.find(sel)
        change(clip)
        self._session.project.sort()
        self.tracks.redraw()
        self._player.schedule_frame()

    def format_changed(self) -> None:
        self._session.snapshot()
        self._session.project.width, self._session.project.height = SIZES.get(
            self._size.get(), (1920, 1080)
        )
        self._session.project.fps = float(self._fps.get() or 30)
        self._player.schedule_frame()

    def add_media(self) -> None:
        for p in dialogs.askopenfilenames(title=t_or("timeline.add_media", "+ Add media…")):
            self.add_to_bin(p)

    def add_to_bin(self, path: str) -> None:
        if path not in self.media:
            self.media.append(path)
            self._bin.insert("end", os.path.basename(path))
            self._bin.selection_clear(0, "end")
            self._bin.selection_set("end")

    def place_selected(self, kind: str) -> None:
        rows = selected_rows(self._bin)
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
            messagebox.showwarning(t("common.warning"), t("common.no_input"), parent=self._page)
            return
        self.place(path, kind, info)

    def place(self, path: str, kind: str, info: ff.MediaInfo | None = None) -> tl.Clip | None:
        """Put *path* on the first track of *kind*: the end of the main track,
        or at the playhead on an overlay or music track."""
        info = info or ff.try_probe(path)
        if info is None:
            messagebox.showwarning(t("common.warning"), t("common.no_input"), parent=self._page)
            return None
        track = next((tr for tr in self._session.project.tracks if tr.kind == kind), None)
        if track is None:
            return None
        start = (
            max((c.end for c in track.clips), default=0.0)
            if kind == "main"
            else self.tracks.playhead
        )
        clip = tl.clip_for(path, info, start, kind="audio" if kind == "audio" else "")
        if kind == "audio" and info.has_video and not info.has_audio:
            return None
        self._session.snapshot()
        track.clips.append(clip)
        self._session.project.sort()
        self.tracks.selected = clip.id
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
        main = next((tr for tr in self._session.project.tracks if tr.kind == "main"), None)
        if info is None or main is None or not ranges:
            return
        self.add_to_bin(src)
        self._session.snapshot()
        at = max((c.end for c in main.clips), default=0.0)
        for a, b in ranges:
            clip = tl.clip_for(src, info, at)
            clip.src_in, clip.src_out = a, b
            main.clips.append(clip)
            at = clip.end
        self._session.project.sort()
        self.refresh()

    def add_text(self) -> tl.Clip | None:
        track = next((tr for tr in self._session.project.tracks if tr.kind == "text"), None)
        if track is None:
            return None
        self._session.snapshot()
        clip = tl.Clip(
            "text", self.tracks.playhead, text=t_or("timeline.your_title", "Your title"), length=3.0
        )
        clip.y = 80.0
        track.clips.append(clip)
        self._session.project.sort()
        self.tracks.selected = clip.id
        self.refresh()
        return clip

    def split(self) -> None:
        sel = self.tracks.selected
        if sel is None:
            return
        self._session.snapshot()
        second = self._session.project.split(sel, self.tracks.playhead)
        if second is None:
            self._session.undo_steps.pop()
            return
        self.tracks.selected = second.id
        self.refresh()

    def delete(self) -> None:
        sel = self.tracks.selected
        if sel is None:
            return
        self._session.snapshot()
        self._session.project.remove(sel)
        self.tracks.selected = None
        self.refresh()

    def ripple_delete(self) -> None:
        """Delete the chosen clip and pull the rest of its track back into its place."""
        sel = self.tracks.selected
        if sel is None:
            return
        self._session.snapshot()
        self._session.project.ripple_remove(sel)
        self.tracks.selected = None
        self.refresh()

    def close_gaps(self) -> None:
        """The chosen clip's track (else the main one) without gaps between clips."""
        sel = self.tracks.selected
        try:
            track = self._session.project.find(sel)[0] if sel else None
        except KeyError:
            track = None
        track = track or next(
            (tr for tr in self._session.project.tracks if tr.kind == "main"), None
        )
        if track is None or not track.clips:
            return
        self._session.snapshot()
        self._session.project.close_gaps(track.id)
        self.refresh()

    def copy(self) -> None:
        sel = self.tracks.selected
        if sel is not None:
            with contextlib.suppress(KeyError):
                self.clipboard = self._session.project.find(sel)[1]

    def paste(self) -> tl.Clip | None:
        """The copied clip at the playhead: on the chosen clip's track when it fits
        there, else on the first track it fits."""
        clip = self.clipboard
        if clip is None:
            return None
        fits = FITS.get(clip.kind, ())
        sel = self.tracks.selected
        here = None
        if sel is not None:
            with contextlib.suppress(KeyError):
                here = self._session.project.find(sel)[0]
        track = here if here is not None and here.kind in fits else None
        track = track or next((tr for tr in self._session.project.tracks if tr.kind in fits), None)
        if track is None:
            return None
        self._session.snapshot()
        copy = self._session.project.insert_copy(clip, track.id, self.tracks.playhead)
        self.tracks.selected = copy.id
        self.refresh()
        return copy

    def duplicate(self) -> tl.Clip | None:
        sel = self.tracks.selected
        if sel is None:
            return None
        self._session.snapshot()
        copy = self._session.project.duplicate(sel)
        self.tracks.selected = copy.id
        self.refresh()
        return copy

    def detach_audio(self) -> tl.Clip | None:
        """The chosen video clip's sound as its own clip on the music track."""
        sel = self.tracks.selected
        if sel is None:
            return None
        self._session.snapshot()
        sound = self._session.project.detach_audio(sel)
        if sound is None:
            self._session.undo_steps.pop()
            self._page.bell()
            return None
        self.refresh()
        return sound

    def add_track(self, kind: str) -> tl.Track:
        self._session.snapshot()
        track = self._session.project.add_track(kind)
        self.refresh()
        return track

    def zoom_fit(self) -> None:
        """The whole project across the width of the tracks."""
        room = self.tracks.winfo_width() - px(HEADER_W) - px(30)
        if self._session.project.duration > 0 and room > 50:
            self.tracks.set_zoom(room / self._session.project.duration)
