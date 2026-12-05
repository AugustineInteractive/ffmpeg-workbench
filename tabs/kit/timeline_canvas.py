"""
tabs/kit/timeline_canvas.py - the Timeline Editor's tracks and clips
(tabs/timeline_editor.py is the page, core/timeline.py the project).

Drawn on one canvas: the time ruler on top (click or drag it to move the
playhead), a header per track (its name; click 👁 / 🔊 to hide or mute it),
and the clips as blocks.  Drag a clip to move it - to another track of the
same kind too - or one of its ends to trim it; edges snap to the playhead
and to other clips.  Ctrl + wheel zooms, the wheel scrolls.  Video and
picture clips show small pictures from along them, sound clips their
waveform (both read once per file, in the background: core/timeline_media.py).
"""

from __future__ import annotations

import base64
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass

from core import tasks
from core import timeline as tl
from core import timeline_media as tm
from core.scaling import px
from core.skins import UI_FONT
from tabs.kit.tktyped import draw_image

HEADER_W = 150
RULER_H = 26
TRACK_H = 52
EDGE = 7  # pixels at a clip's ends that trim instead of move
SNAP = 9  # pixels within which an edge snaps

CLIP_COLOURS = {
    "video": "#3A6EA5",
    "image": "#6A4FA3",
    "audio": "#2E8B57",
    "text": "#B8860B",
}
#: which track kinds a clip of each kind may go on
FITS = {
    "video": ("main", "overlay"),
    "image": ("main", "overlay"),
    "audio": ("audio",),
    "text": ("text",),
}


MAX_TILES = 300  # pictures drawn in one clip, at most
MAX_POINTS = 1500  # waveform points in one clip, at most


class _Looks:
    """Waveforms and pictures for the clips: read once per file in the
    background; *ready()* is called when some arrive."""

    def __init__(self, master: tk.Misc, ready: Callable[[], object]) -> None:
        self.master = master
        self.ready = ready
        self.peaks: dict[str, list[float]] = {}
        self.pictures: dict[str, list[tuple[float, tk.PhotoImage]]] = {}
        self._asked: set[tuple[str, str]] = set()

    def peaks_of(self, path: str) -> list[float] | None:
        if path not in self.peaks and ("peaks", path) not in self._asked:
            self._asked.add(("peaks", path))
            tasks.submit(
                lambda: tm.peaks(path),
                on_done=lambda v: self._got_peaks(path, v),
                name="TimelineWaveform",
            )
        return self.peaks.get(path)

    def pictures_of(
        self, path: str, duration: float, height: int
    ) -> list[tuple[float, tk.PhotoImage]]:
        if path not in self.pictures and ("pictures", path) not in self._asked:
            self._asked.add(("pictures", path))
            tasks.submit(
                lambda: tm.thumbnails(path, duration, height),
                on_done=lambda shots: self._got_pictures(path, shots),
                name="TimelinePictures",
            )
        return self.pictures.get(path, [])

    def _photos(self, shots: list[tuple[float, bytes]]) -> list[tuple[float, tk.PhotoImage]]:
        out: list[tuple[float, tk.PhotoImage]] = []
        for t, png in shots:
            try:
                out.append((t, tk.PhotoImage(master=self.master, data=base64.b64encode(png))))
            except tk.TclError:
                continue
        return out

    def _got_peaks(self, path: str, levels: list[float]) -> None:
        self.peaks[path] = levels
        self.ready()

    def _got_pictures(self, path: str, shots: list[tuple[float, bytes]]) -> None:
        self.pictures[path] = self._photos(shots)
        self.ready()


@dataclass
class _Drag:
    clip_id: str
    mode: str  # "move", "left", "right"
    x0: float
    start: float
    length: float
    src_in: float
    track_id: str


class TimelineCanvas(tk.Canvas):
    """The project's tracks.  *changed(what)* is called after each edit ("edit")
    and when the playhead or the selection moves ("playhead", "select");
    *before_edit()* just before an edit starts (the page keeps an undo step)."""

    def __init__(
        self,
        parent: tk.Misc,
        project: tl.Project,
        *,
        changed: Callable[[str], object],
        before_edit: Callable[[], object],
        colours: dict[str, str],
    ) -> None:
        super().__init__(
            parent, highlightthickness=0, bg=colours.get("bg", "#1E1E1E"), height=px(260)
        )
        self.project = project
        self._changed = changed
        self._before_edit = before_edit
        self.clr = colours
        self.zoom = 60.0  # pixels per second
        self.playhead = 0.0
        self.selected: str | None = None
        self._drag: _Drag | None = None
        self._scrub = False
        self._redraw_job: str | None = None
        self.looks = _Looks(self, self._redraw_soon)
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Motion>", self._hover)
        self.bind("<Control-MouseWheel>", self._wheel_zoom)
        self.bind("<Control-Button-4>", lambda _e: self.set_zoom(self.zoom * 1.25))
        self.bind("<Control-Button-5>", lambda _e: self.set_zoom(self.zoom / 1.25))

    # ── geometry ─────────────────────────────────────────────────────────────

    def x_of(self, t: float) -> float:
        return px(HEADER_W) + t * self.zoom

    def t_of(self, x: float) -> float:
        return max(0.0, (self.canvasx(x) - px(HEADER_W)) / self.zoom)

    def track_at(self, y: float) -> tl.Track | None:
        row = int((self.canvasy(y) - px(RULER_H)) // px(TRACK_H))
        tracks = self.project.tracks
        return tracks[row] if 0 <= row < len(tracks) and y > px(RULER_H) else None

    def _row_y(self, i: int) -> float:
        return px(RULER_H) + i * px(TRACK_H)

    def set_zoom(self, zoom: float) -> None:
        self.zoom = min(800.0, max(4.0, zoom))
        self.redraw()

    def _wheel_zoom(self, e: tk.Event[tk.Misc]) -> None:
        self.set_zoom(self.zoom * (1.25 if e.delta > 0 else 0.8))

    # ── drawing ──────────────────────────────────────────────────────────────

    def _redraw_soon(self) -> None:
        if self._redraw_job is None and self.winfo_exists():
            self._redraw_job = self.after_idle(self._redraw_now)

    def _redraw_now(self) -> None:
        self._redraw_job = None
        if self._drag is None:  # not in the middle of a drag
            self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        end = max(self.project.duration, self.playhead) + 10
        width = max(self.winfo_width(), int(self.x_of(end)))
        height = self._row_y(len(self.project.tracks)) + px(8)
        self.configure(scrollregion=(0, 0, width, height))
        self._draw_ruler(end)
        for i, track in enumerate(self.project.tracks):
            self._draw_track(i, track, width)
        x = self.x_of(self.playhead)
        self.create_line(x, 0, x, height, fill="#FF4D4D", width=px(2), tags="playhead")
        self.create_polygon(
            x - px(6), 0, x + px(6), 0, x, px(10), fill="#FF4D4D", outline="", tags="playhead"
        )

    def _draw_ruler(self, end: float) -> None:
        fg = self.clr.get("fgdim", "#888888")
        self.create_rectangle(
            0, 0, self.x_of(end), px(RULER_H), fill=self.clr.get("panel", "#2A2A2A"), width=0
        )
        step = next(s for s in (0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300) if s * self.zoom >= 70)
        t = 0.0
        while t <= end:
            x = self.x_of(t)
            self.create_line(x, px(RULER_H) - px(8), x, px(RULER_H), fill=fg)
            mins, secs = divmod(int(t), 60)
            label = f"{mins}:{secs:02d}" + (f".{int((t % 1) * 10)}" if step < 1 else "")
            self.create_text(x + px(3), px(4), text=label, anchor="nw", fill=fg, font=(UI_FONT, 8))
            t += step

    def _draw_track(self, i: int, track: tl.Track, width: float) -> None:
        y = self._row_y(i)
        h = px(TRACK_H)
        stripe = self.clr.get("bg", "#1E1E1E") if i % 2 else self.clr.get("panel", "#262626")
        self.create_rectangle(0, y, width, y + h, fill=stripe, width=0)
        self.create_line(0, y + h, width, y + h, fill=self.clr.get("border", "#333333"))
        for c in track.clips:
            self._draw_clip(c, y, h)
        # the header last, so clips scroll under it
        self.create_rectangle(
            0, y, px(HEADER_W), y + h, fill=self.clr.get("panel", "#2A2A2A"), width=0
        )
        icon = {"main": "🎬", "overlay": "🖼", "text": "T", "audio": "♪"}[track.kind]
        self.create_text(
            px(8),
            y + h / 2,
            text=f"{icon}  {track.name}",
            anchor="w",
            fill=self.clr.get("fg", "#DDDDDD"),
            font=(UI_FONT, 9, "bold"),
        )
        toggle = (
            ("🔇" if track.muted else "🔊")
            if track.kind == "audio"
            else ("🚫" if track.hidden else "👁")
        )
        self.create_text(
            px(HEADER_W) - px(12),
            y + h / 2,
            text=toggle,
            anchor="e",
            fill=self.clr.get("fgdim", "#999999"),
            font=(UI_FONT, 10),
            tags=(f"toggle:{track.id}",),
        )

    def _draw_clip(self, c: tl.Clip, y: float, h: float) -> None:
        x0, x1 = self.x_of(c.start), self.x_of(c.end)
        sel = c.id == self.selected
        fill = CLIP_COLOURS.get(c.kind, "#555555")
        self.create_rectangle(
            x0,
            y + px(4),
            x1,
            y + h - px(4),
            fill=fill,
            outline="#FFFFFF" if sel else "#111111",
            width=px(2) if sel else 1,
            tags=(f"clip:{c.id}",),
        )
        top, bottom = y + px(4) + 2, y + h - px(4) - 1
        if c.path and c.kind in ("video", "image"):
            self._draw_pictures(c, x0, x1, top, bottom)
        elif c.path and c.kind == "audio":
            self._draw_waveform(c, x0, x1, top, bottom)
        if c.crossfade > 0:
            self.create_polygon(
                x0,
                y + h - px(4),
                x0 + c.crossfade * self.zoom,
                y + px(4),
                x0 + c.crossfade * self.zoom,
                y + h - px(4),
                fill="#000000",
                stipple="gray50",
            )
        name = (
            tl.describe(c)
            + (f"  ✨{_effect_name(c.effect)}" if c.effect else "")
            + (f"  {c.speed:g}×" if abs(c.speed - 1) > 1e-3 else "")
        )
        if x1 - x0 > px(24):
            label = self.create_text(
                x0 + px(6),
                y + px(8),
                text=name,
                anchor="nw",
                fill="#FFFFFF",
                font=(UI_FONT, 8),
                width=max(1, x1 - x0 - px(10)),
            )
            box = self.bbox(label)
            if box:  # a dark band behind the name, so it reads over pictures
                band = self.create_rectangle(
                    box[0] - 2, box[1] - 1, box[2] + 2, box[3] + 1, fill="#1A1A1A", width=0
                )
                self.tag_raise(label, band)

    def _source_time(self, c: tl.Clip, x: float, x0: float) -> float:
        """The source's time shown at canvas *x* of clip *c* (which starts at *x0*)."""
        return c.src_in + (x - x0) / self.zoom * c.speed

    def _draw_pictures(self, c: tl.Clip, x0: float, x1: float, top: float, bottom: float) -> None:
        duration = 0.0 if c.kind == "image" else c.src_duration
        shots = self.looks.pictures_of(c.path, duration, max(8, int(bottom - top)))
        if not shots:
            return
        tile = max(8, shots[0][1].width())
        x = x0 + 1
        for _ in range(MAX_TILES):
            if x + tile > x1 - 1:
                break
            at = self._source_time(c, x + tile / 2, x0)
            photo = min(shots, key=lambda s: abs(s[0] - at))[1]
            draw_image(self, x, top, photo, anchor="nw")
            x += tile

    def _draw_waveform(self, c: tl.Clip, x0: float, x1: float, top: float, bottom: float) -> None:
        levels = self.looks.peaks_of(c.path)
        if not levels or x1 - x0 < 4:
            return
        mid, half = (top + bottom) / 2, (bottom - top) / 2
        rate = tm.PEAKS_PER_SECOND
        step = max(2.0, (x1 - x0) / MAX_POINTS)
        upper: list[float] = []
        lower: list[float] = []
        x = x0 + 1
        while x < x1 - 1:
            a = int(self._source_time(c, x, x0) * rate)
            b = max(a + 1, int(self._source_time(c, x + step, x0) * rate))
            peak = max(levels[a:b], default=0.0) * c.volume if a < len(levels) else 0.0
            level = min(1.0, peak) ** 0.5  # square root: quiet sound still shows
            upper += [x, mid - level * half]
            lower += [x, mid + level * half]
            x += step
        if len(upper) >= 4:
            points = upper + [v for i in range(len(lower) - 2, -1, -2) for v in lower[i : i + 2]]
            self.create_polygon(*points, fill="#A8E6B8", outline="")

    # ── mouse ────────────────────────────────────────────────────────────────

    def clip_at(self, x: float, y: float) -> tuple[tl.Track, tl.Clip] | None:
        track = self.track_at(y)
        if track is None:
            return None
        t = self.t_of(x)
        for c in reversed(track.clips):
            if c.start <= t <= c.end:
                return track, c
        return None

    def _hover(self, e: tk.Event[tk.Misc]) -> None:
        hit = self.clip_at(e.x, e.y)
        cursor = ""
        if hit is not None:
            _t, c = hit
            dx0 = abs(self.canvasx(e.x) - self.x_of(c.start))
            dx1 = abs(self.canvasx(e.x) - self.x_of(c.end))
            cursor = "sb_h_double_arrow" if min(dx0, dx1) <= px(EDGE) else "fleur"
        self.configure(cursor=cursor)

    def _press(self, e: tk.Event[tk.Misc]) -> None:
        self.focus_set()
        cx = self.canvasx(e.x)
        if self.canvasy(e.y) <= px(RULER_H):
            self._scrub = True
            self.set_playhead(self.t_of(e.x))
            return
        if cx < px(HEADER_W):
            self._toggle_track(e.y)
            return
        hit = self.clip_at(e.x, e.y)
        if hit is None:
            self.selected = None
            self.set_playhead(self.t_of(e.x))
            self._changed("select")
            return
        track, c = hit
        self.selected = c.id
        mode = "move"
        if abs(cx - self.x_of(c.start)) <= px(EDGE):
            mode = "left"
        elif abs(cx - self.x_of(c.end)) <= px(EDGE):
            mode = "right"
        self._before_edit()
        self._drag = _Drag(c.id, mode, cx, c.start, c.duration, c.src_in, track.id)
        self.redraw()
        self._changed("select")

    def _toggle_track(self, y: float) -> None:
        track = self.track_at(y)
        if track is None:
            return
        self._before_edit()
        if track.kind == "audio":
            track.muted = not track.muted
        else:
            track.hidden = not track.hidden
        self.redraw()
        self._changed("edit")

    def _snap(self, t: float, skip: str) -> float:
        points = [self.playhead, 0.0]
        points += [
            x
            for tr in self.project.tracks
            for c in tr.clips
            if c.id != skip
            for x in (c.start, c.end)
        ]
        best = min(points, key=lambda p: abs(p - t), default=t)
        return best if abs(best - t) * self.zoom <= px(SNAP) else t

    def _motion(self, e: tk.Event[tk.Misc]) -> None:
        if self._scrub:
            self.set_playhead(self.t_of(e.x))
            return
        d = self._drag
        if d is None:
            return
        _track, c = self.project.find(d.clip_id)
        dt = (self.canvasx(e.x) - d.x0) / self.zoom
        if d.mode == "move":
            start = max(0.0, d.start + dt)
            snapped = self._snap(start, c.id)
            end_snap = self._snap(start + d.length, c.id)
            c.start = snapped if snapped != start else max(0.0, end_snap - d.length)
            self._move_track(c, e.y)
        elif d.mode == "left":
            self._trim_left(c, d, dt)
        else:
            self._trim_right(c, d, dt)
        self.redraw()

    def _move_track(self, c: tl.Clip, y: float) -> None:
        """Dragged over another track it fits on: it moves there."""
        target = self.track_at(y)
        here, _c = self.project.find(c.id)
        if target is None or target is here or target.kind not in FITS.get(c.kind, ()):
            return
        here.clips.remove(c)
        target.clips.append(c)

    def _trim_left(self, c: tl.Clip, d: _Drag, dt: float) -> None:
        new_start = self._snap(max(0.0, d.start + dt), c.id)
        new_start = min(new_start, d.start + d.length - 0.1)
        moved = new_start - d.start
        if c.kind in ("image", "text"):
            c.length = d.length - moved
        else:
            c.src_in = max(0.0, d.src_in + moved * c.speed)
            new_start = d.start + (c.src_in - d.src_in) / c.speed
        c.start = new_start

    def _trim_right(self, c: tl.Clip, d: _Drag, dt: float) -> None:
        end = self._snap(d.start + d.length + dt, c.id)
        length = max(0.1, end - c.start)
        if c.kind in ("image", "text"):
            c.length = length
            return
        limit = c.src_duration or 1e9
        c.src_out = min(limit, c.src_in + length * c.speed)

    def _release(self, _e: tk.Event[tk.Misc]) -> None:
        if self._scrub:
            self._scrub = False
            return
        if self._drag is not None:
            self._drag = None
            self.project.sort()
            self.redraw()
            self._changed("edit")

    def set_playhead(self, t: float) -> None:
        self.playhead = max(0.0, t)
        self.delete("playhead")
        x = self.x_of(self.playhead)
        h = self._row_y(len(self.project.tracks))
        self.create_line(x, 0, x, h, fill="#FF4D4D", width=px(2), tags="playhead")
        self.create_polygon(
            x - px(6), 0, x + px(6), 0, x, px(10), fill="#FF4D4D", outline="", tags="playhead"
        )
        self._changed("playhead")


def _effect_name(effect: str) -> str:
    """An effect's name as shown (its id when it is unknown)."""
    from tabs.kit.effect_lab import NAMES

    return NAMES.get(effect, effect)
