"""Timeline Editor: editing - placing clips, text, split, delete, ripple delete,
close gaps, copy and paste, tracks and zoom; each edit undoable."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from typing import TYPE_CHECKING

from core import ffmpeg as ff
from core import tasks
from core import timeline as tl
from core.i18n import t, t_or
from core.timeline_files import SIZES
from gui.kit import dialogs
from gui.kit.var import StringVar
from gui.pages.timeline.playback import Playback
from gui.pages.timeline.session import Session
from gui.pages.timeline.tracks import FITS, Tracks

if TYPE_CHECKING:
    from gui.pages.timeline.inspector import Inspector
    from gui.pages.timeline.media_bin import MediaBin


class Edits:
    """Every edit, each one undoable (*session* keeps the steps), on *canvas*
    (the tracks); *picture* is the page's (size, fps) settings."""

    def __init__(
        self,
        session: Session,
        player: Playback,
        canvas: Tracks,
        *,
        picture: tuple[StringVar, StringVar],
    ) -> None:
        self._session = session
        self._player = player
        self.tracks = canvas
        self._size, self._fps = picture
        self.clipboard: tl.Clip | None = None
        self.inspector: Inspector | None = None  # attached once made
        self.bin: MediaBin | None = None

    @property
    def _project(self) -> tl.Project:
        return self._session.project

    def refresh(self) -> None:
        """Redraw the tracks, the chosen clip's settings and the preview."""
        self.tracks.redraw()
        self._show_selected()
        self._player.schedule_frame()

    def _show_selected(self) -> None:
        if self.inspector is None:
            return
        sel = self.tracks.selected
        try:
            track, clip = self._project.find(sel) if sel else (None, None)
        except KeyError:
            track, clip = None, None
        self.inspector.show(track, clip)

    def canvas_changed(self, what: str) -> None:
        if what == "select":
            self._show_selected()
        if what in ("edit", "playhead", "select"):
            self._player.schedule_frame()
        if what == "edit":
            self._session.edited()
            self._show_selected()

    def edit_clip(self, change: Callable[[tl.Clip], object]) -> None:
        """Apply *change* to the chosen clip, with an undo step."""
        sel = self.tracks.selected
        if sel is None:
            return
        try:
            _track, clip = self._project.find(sel)
        except KeyError:
            return
        self._session.snapshot()
        change(clip)
        self._project.sort()
        self.tracks.redraw()
        self._player.schedule_frame()

    def format_changed(self) -> None:
        w, h = SIZES.get(self._size.get(), (1920, 1080))
        fps = float(self._fps.get() or 30)
        p = self._project
        if (p.width, p.height, p.fps) == (w, h, fps):  # (a project opened: already so)
            return
        self._session.snapshot()
        p.width, p.height, p.fps = w, h, fps
        self._player.schedule_frame()

    def add_to_bin(self, path: str) -> None:
        if self.bin is not None:
            self.bin.add(path)

    def place_selected(self, kind: str) -> None:
        if self.bin is not None:
            self.bin.place_chosen(kind)

    def place_later(self, path: str, kind: str) -> None:
        """:meth:`place`, with the file read in the background (never on the UI thread)."""
        tasks.submit(
            lambda: ff.try_probe(path),
            on_done=lambda info: self._probed(path, kind, info),
            name="TimelineProbe",
        )

    def _probed(self, path: str, kind: str, info: ff.MediaInfo | None) -> None:
        if info is None:
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return
        self.place(path, kind, info)

    def place(self, path: str, kind: str, info: ff.MediaInfo | None = None) -> tl.Clip | None:
        """Put *path* on the first track of *kind*: the end of the main track,
        or at the playhead on an overlay or music track."""
        info = info or ff.try_probe(path)
        if info is None:
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return None
        track = next((tr for tr in self._project.tracks if tr.kind == kind), None)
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
        self._project.sort()
        self.tracks.selected = clip.id
        self.refresh()
        return clip

    def take_clips(self, src: str, ranges: list[tuple[float, float]]) -> None:
        """Parts of *src* one after another at the end of the main track
        (sent by Auto Highlights)."""
        tasks.submit(
            lambda: ff.try_probe(src),
            on_done=lambda info: self._add_clips(src, ranges, info),
            name="TimelineProbe",
        )

    def _add_clips(
        self, src: str, ranges: list[tuple[float, float]], info: ff.MediaInfo | None
    ) -> None:
        main = next((tr for tr in self._project.tracks if tr.kind == "main"), None)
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
        self._project.sort()
        self.refresh()

    def add_text(self) -> tl.Clip | None:
        track = next((tr for tr in self._project.tracks if tr.kind == "text"), None)
        if track is None:
            return None
        self._session.snapshot()
        clip = tl.Clip(
            "text", self.tracks.playhead, text=t_or("timeline.your_title", "Your title"), length=3.0
        )
        clip.y = 80.0
        track.clips.append(clip)
        self._project.sort()
        self.tracks.selected = clip.id
        self.refresh()
        return clip

    def split(self) -> None:
        sel = self.tracks.selected
        if sel is None:
            return
        self._session.snapshot()
        second = self._project.split(sel, self.tracks.playhead)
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
        self._project.remove(sel)
        self.tracks.selected = None
        self.refresh()

    def ripple_delete(self) -> None:
        """Delete the chosen clip and pull the rest of its track back into its place."""
        sel = self.tracks.selected
        if sel is None:
            return
        self._session.snapshot()
        self._project.ripple_remove(sel)
        self.tracks.selected = None
        self.refresh()

    def close_gaps(self) -> None:
        """The chosen clip's track (else the main one) without gaps between clips."""
        sel = self.tracks.selected
        try:
            track = self._project.find(sel)[0] if sel else None
        except KeyError:
            track = None
        track = track or next((tr for tr in self._project.tracks if tr.kind == "main"), None)
        if track is None or not track.clips:
            return
        self._session.snapshot()
        self._project.close_gaps(track.id)
        self.refresh()

    def copy(self) -> None:
        sel = self.tracks.selected
        if sel is not None:
            with contextlib.suppress(KeyError):
                self.clipboard = self._project.find(sel)[1]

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
                here = self._project.find(sel)[0]
        track = here if here is not None and here.kind in fits else None
        track = track or next((tr for tr in self._project.tracks if tr.kind in fits), None)
        if track is None:
            return None
        self._session.snapshot()
        copy = self._project.insert_copy(clip, track.id, self.tracks.playhead)
        self.tracks.selected = copy.id
        self.refresh()
        return copy

    def duplicate(self) -> tl.Clip | None:
        sel = self.tracks.selected
        if sel is None:
            return None
        self._session.snapshot()
        copy = self._project.duplicate(sel)
        self.tracks.selected = copy.id
        self.refresh()
        return copy

    def detach_audio(self) -> tl.Clip | None:
        """The chosen video clip's sound as its own clip on the music track."""
        sel = self.tracks.selected
        if sel is None:
            return None
        self._session.snapshot()
        sound = self._project.detach_audio(sel)
        if sound is None:
            self._session.undo_steps.pop()
            return None
        self.refresh()
        return sound

    def add_track(self, kind: str) -> tl.Track:
        self._session.snapshot()
        track = self._project.add_track(kind)
        self.refresh()
        return track

    def zoom_fit(self) -> None:
        """The whole project across the width of the tracks."""
        room = self.tracks.view_width - 30
        if self._project.duration > 0 and room > 50:
            self.tracks.set_zoom(room / self._project.duration)
