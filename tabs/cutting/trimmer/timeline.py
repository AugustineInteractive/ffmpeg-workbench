"""Quick Trimmer: the marks (keep from / until, the preview time) and the timeline
drawn from them - a track with the kept part, its two handles and the playhead,
all draggable."""

from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable, Sequence

from core import ffmpeg as ff
from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT

logger = logging.getLogger("crossfader.cutting.trimmer")


def fmt_time(seconds: float) -> str:
    """Seconds -> MM:SS.mmm (or HH:MM:SS.mmm)."""
    return ff.format_time(seconds)


class Marks:
    """Where the kept part starts and ends (as typed), and the preview time."""

    def __init__(self) -> None:
        self.start = tk.StringVar(value="00:00.00")
        self.end = tk.StringVar(value="00:00.00")
        self.scrub = tk.DoubleVar(value=0.0)
        self.duration = 0.0

    @staticmethod
    def seconds(var: tk.StringVar, default: float) -> float:
        try:
            return ff.parse_time(var.get())
        except ValueError:
            return default

    def span(self) -> tuple[float, float]:
        """(start, end) as typed - the whole video where one can't be read."""
        return self.seconds(self.start, 0.0), self.seconds(self.end, self.duration)


class TrimTimeline:
    """The canvas; dragging a handle moves that mark, anywhere else the playhead.
    *moved(t, what)* after every drag of *what* ("start", "end" or "scrub"): the
    page shows that frame."""

    _HR = 9  # handle radius

    def __init__(
        self, parent: tk.Misc, marks: Marks, moved: Callable[[float, str], object]
    ) -> None:
        self._marks = marks
        self._moved = moved
        self._dragging: str | None = None
        #: keyframe times to mark on the track (where a lossless cut can start)
        self.keyframes: Sequence[float] = ()
        self.canvas = tk.Canvas(parent, bg=CLR["console_bg"], height=px(110), highlightthickness=0)
        self.canvas.pack(fill="x")
        self.canvas.bind("<Configure>", lambda _: self.draw())
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", lambda _: self._release())

    def _t2x(self, at: float, w: int) -> int:
        p = px(24)
        duration = self._marks.duration
        if duration <= 0:
            return p
        return p + int((at / duration) * (w - 2 * p))

    def _x2t(self, x: float, w: int) -> float:
        p = px(24)
        duration = self._marks.duration
        if duration <= 0:
            return 0.0
        return max(0.0, min(1.0, (x - p) / max(1, w - 2 * p))) * duration

    def draw(self, *_: object) -> None:
        c = self.canvas
        w = c.winfo_width()
        h = c.winfo_height()
        if w < px(10):
            return
        try:
            c.delete("all")
            c.create_rectangle(0, 0, w, h, fill="#0D0D0D", outline="")
            if self._marks.duration <= 0:
                c.create_text(
                    w // 2,
                    h // 2,
                    text=t("trimmer.load_a_video_to_see_the_timeline"),
                    fill=CLR["fgdim"],
                    font=(UI_FONT, 10),
                )
                return
            s_sec, e_sec = self._marks.span()
            xs, xe = self._t2x(s_sec, w), self._t2x(e_sec, w)
            self._draw_track(w, h // 2, xs, xe)
            self._draw_keyframes(w, h // 2)
            self._draw_playhead(self._t2x(float(self._marks.scrub.get()), w), h // 2)
            self._draw_handles(h // 2, (xs, s_sec), (xe, e_sec))
        except (tk.TclError, ValueError):
            logger.debug("draw: best-effort step failed", exc_info=True)

    def _draw_track(self, w: int, cy: int, xs: int, xe: int) -> None:
        """The track, the selection on it, and a tick (with its time) every tenth."""
        c = self.canvas
        c.create_rectangle(px(24), cy - px(4), w - px(24), cy + px(4), fill="#2A2A2A", outline="")
        c.create_rectangle(xs, cy - px(4), xe, cy + px(4), fill="#1A5A98", outline="")
        for i in range(11):
            tick_time = self._marks.duration * i / 10
            tx = self._t2x(tick_time, w)
            c.create_line(tx, cy + px(6), tx, cy + px(14), fill="#444444", width=px(1))
            c.create_text(
                tx,
                cy + px(22),
                text=f"{int(tick_time // 60):02d}:{int(tick_time % 60):02d}",
                fill="#444444",
                font=(UI_FONT, 7),
            )

    def _draw_keyframes(self, w: int, cy: int) -> None:
        """A short tick above the track at each keyframe (one per pixel at most)."""
        drawn: set[int] = set()
        for k in self.keyframes:
            x = self._t2x(k, w)
            if x not in drawn:
                drawn.add(x)
                self.canvas.create_line(
                    x, cy - px(11), x, cy - px(5), fill="#B0B0B0", width=px(1), tags="keyframe"
                )

    def _draw_playhead(self, xp: int, cy: int) -> None:
        """A yellow line through the track, with a triangle on top."""
        c = self.canvas
        c.create_line(xp, cy - px(18), xp, cy + px(18), fill="#FFEB3B", width=px(2))
        c.create_polygon(
            xp - px(7),
            cy - px(18),
            xp + px(7),
            cy - px(18),
            xp,
            cy - px(8),
            fill="#FFEB3B",
            outline="#000000",
            width=px(1),
        )

    def _draw_handles(self, cy: int, start: tuple[int, float], end: tuple[int, float]) -> None:
        """The start (green) and end (red) handles with their times, and the length above."""
        c = self.canvas
        hr = px(self._HR)
        (xs, s_sec), (xe, e_sec) = start, end
        c.create_oval(
            xs - hr, cy - hr, xs + hr, cy + hr, fill="#4CAF50", outline="white", width=px(2)
        )
        c.create_text(
            xs,
            cy - px(20),
            text=t("trimmer.start_s_sec", s_sec=fmt_time(s_sec)),
            fill="#4CAF50",
            font=(MONO_FONT, 8, "bold"),
        )
        c.create_oval(
            xe - hr, cy - hr, xe + hr, cy + hr, fill="#F44336", outline="white", width=px(2)
        )
        c.create_text(
            xe,
            cy + px(36),
            text=t("trimmer.end_e_sec", e_sec=fmt_time(e_sec)),
            fill="#F44336",
            font=(MONO_FONT, 8, "bold"),
        )
        c.create_text(
            (xs + xe) // 2,
            px(14),
            text=t("trimmer.clip_length_value", value=fmt_time(max(0.0, e_sec - s_sec))),
            fill="white",
            font=(UI_FONT, 9, "bold"),
        )

    def _press(self, ev: tk.Event[tk.Misc]) -> None:
        w = self.canvas.winfo_width()
        s_sec, e_sec = self._marks.span()
        try:
            xs = self._t2x(s_sec, w)
            xe = self._t2x(e_sec, w)
            xp = self._t2x(float(self._marks.scrub.get()), w)
        except (ValueError, tk.TclError):
            return

        def near(a: float, b: float) -> bool:
            return abs(a - b) < px(14)

        if near(ev.x, xs):
            self._dragging = "start"
        elif near(ev.x, xe):
            self._dragging = "end"
        elif near(ev.x, xp):
            self._dragging = "scrub"
        else:
            self._dragging = "scrub"
            self._marks.scrub.set(self._x2t(ev.x, w))
            self.draw()

    def _drag(self, ev: tk.Event[tk.Misc]) -> None:
        if not self._dragging:
            return
        at = self._x2t(ev.x, self.canvas.winfo_width())
        s_sec, e_sec = self._marks.span()
        if self._dragging == "start":
            at = max(0.0, min(at, e_sec - 0.1))
            self._marks.start.set(fmt_time(at))
        elif self._dragging == "end":
            at = max(s_sec + 0.1, min(at, self._marks.duration))
            self._marks.end.set(fmt_time(at))
        elif self._dragging == "scrub":
            at = max(0.0, min(at, self._marks.duration))
            self._marks.scrub.set(at)
        self._moved(at, self._dragging)
        self.draw()

    def _release(self) -> None:
        self._dragging = None
