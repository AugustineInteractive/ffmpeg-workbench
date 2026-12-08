"""gui/kit/time_fields.py - choosing a moment, or a part, of a video.

    self.at = Moment("0", source=lambda: self.src_row.path)
    self.part = Span(end_hint=t("..."), here=lambda: self.compare.position)
    start, end = self.part.span()       # ValueError with a sentence when it can't be used

QML: ``MomentField { moment: page.parts.at }``, ``SpanFields { span: page.parts.part }``.
Each field takes 12.5, 1:02.5 or 1:02:03.25.  Beside it, the film button opens a
frame picker on the source (when there is a *source*) and the target button takes
the frame the page's preview shows (when there is a *here*).
"""

from __future__ import annotations

import os
from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ffmpeg as ff
from core.i18n import t
from gui.kit import dialogs
from gui.kit.preview import Preview
from gui.kit.timeline import snap
from gui.kit.var import StringVar

Source = Callable[[], "str | None"]
Here = Callable[[], float]
DEFAULT_FPS = 30.0


def fps_of(path: str | None) -> float:
    """*path*'s frame rate (probes are cached), 30 when unknown."""
    if not path:
        return DEFAULT_FPS
    info = ff.try_probe(path)
    fps = info.fps if info is not None else 0.0
    return fps if 1.0 <= fps <= 1000.0 else DEFAULT_FPS


def seconds_text(seconds: float) -> str:
    """12.5 -> "12.5" (for fields that hold plain seconds)."""
    return f"{seconds:.3f}".rstrip("0").rstrip(".") or "0"


class Moment(QObject):
    """One time field (see the module's docstring)."""

    page_part = True
    pickerChanged = Signal()

    def __init__(
        self,
        value: str = "",
        *,
        source: Source | None = None,
        here: Here | None = None,
        on_change: Callable[[], object] | None = None,
        tip: str = "",
        fmt: Callable[[float], str] = ff.format_time,
    ) -> None:
        super().__init__()
        self.var = StringVar(value)
        self._source, self._here, self._fmt = source, here, fmt
        self._tip = tip or t("time_fields.use_the_frame_shown")
        self._picker: Preview | None = None
        self._fps = DEFAULT_FPS
        if on_change is not None:
            self.var.trace_add("write", lambda *_: on_change())

    # Python ──────────────────────────────────────────────────────────────────
    @property
    def text(self) -> str:
        return str(self.var.get()).strip()

    def set(self, seconds: float | None) -> None:
        self.var.set("" if seconds is None else self._fmt(seconds))

    def seconds(self, default: float | None = None, name: str = "Time") -> float | None:
        """The time in seconds (*default* when empty); ValueError naming the field."""
        if not self.text:
            return default
        try:
            return ff.parse_time(self.text)
        except ValueError:
            raise ValueError(
                f"{name}: '{self.text}' isn't a time - use 12.5, 1:02.5 or 1:02:03."
            ) from None

    @Slot()
    def use_here(self) -> None:
        if self._here is not None:
            self.set(max(0.0, float(self._here())))

    # QML ─────────────────────────────────────────────────────────────────────
    def _g_var(self) -> QObject:
        return self.var

    def _g_can_pick(self) -> bool:
        return self._source is not None

    def _g_can_here(self) -> bool:
        return self._here is not None

    def _g_tip(self) -> str:
        return self._tip

    def _g_picker(self) -> QObject | None:
        return self._picker

    def _g_fps(self) -> float:
        return self._fps

    value = Property(QObject, _g_var, constant=True)  # type: ignore[assignment]
    canPick = Property(bool, _g_can_pick, constant=True)  # type: ignore[assignment]
    canHere = Property(bool, _g_can_here, constant=True)  # type: ignore[assignment]
    hereTip = Property(str, _g_tip, constant=True)  # type: ignore[assignment]
    rate = Property(float, _g_fps, notify=pickerChanged)  # type: ignore[assignment]

    @Slot(result=QObject)
    def startPick(self) -> QObject | None:
        """The frame picker's preview, on the source at the field's time (None, after
        saying why, when there's no video to pick from)."""
        path = self._source() if self._source is not None else None
        if not path or not os.path.isfile(path):
            dialogs.showinfo(t("time_fields.pick_a_frame"), t("time_fields.choose_a_video_first"))
            return None
        self._fps = fps_of(path)
        if self._picker is None:
            self._picker = Preview()
        info = ff.try_probe(path)
        duration = info.duration if info else 0.0
        try:
            start = ff.parse_time(self.text) if self.text else 0.0
        except ValueError:
            start = 0.0
        self._picker.load(path, duration, snap(start, self._fps))
        self.pickerChanged.emit()
        return self._picker

    @Slot(float, int, result=float)
    def step(self, at: float, frames: int) -> float:
        """*at* moved *frames* frames (on the picker's frame grid)."""
        return snap(at, self._fps, frames)

    @Slot(float, result=str)
    def frameLabel(self, at: float) -> str:
        """ "0:01:02.500 · frame 1,876" - where the picker is."""
        at = snap(at, self._fps)
        return t("preview.at_frame_at2", at=ff.format_time(at), at2=round(at * self._fps) + 1)

    @Slot(float)
    def usePicked(self, seconds: float) -> None:
        self.set(snap(seconds, self._fps))


class Span(QObject):
    """``[from] to [to]  (hint)``: part of a video; an empty "to" means the end."""

    page_part = True

    def __init__(
        self,
        *,
        start: str = "0",
        end: str = "",
        joiner: str = "",
        end_hint: str = "",
        source: Source | None = None,
        here: Here | None = None,
        on_change: Callable[[], object] | None = None,
    ) -> None:
        super().__init__()
        self.start = Moment(
            start,
            source=source,
            here=here,
            on_change=on_change,
            tip=t("time_fields.from_the_frame_shown"),
        )
        self.end = Moment(
            end,
            source=source,
            here=here,
            on_change=on_change,
            tip=t("time_fields.to_the_frame_shown"),
        )
        self._joiner = joiner or t("time_fields.to")
        self._hint = end_hint

    def _g_start(self) -> QObject:
        return self.start

    def _g_end(self) -> QObject:
        return self.end

    def _g_joiner(self) -> str:
        return self._joiner

    def _g_hint(self) -> str:
        return self._hint

    first = Property(QObject, _g_start, constant=True)  # type: ignore[assignment]
    last = Property(QObject, _g_end, constant=True)  # type: ignore[assignment]
    joiner = Property(str, _g_joiner, constant=True)  # type: ignore[assignment]
    hint = Property(str, _g_hint, constant=True)  # type: ignore[assignment]

    def span(self, duration: float | None = None) -> tuple[float, float | None]:
        """(start, end) in seconds - end None when empty (the end of the video), never
        past *duration* when known.  ValueError when the times can't be used."""
        a = self.start.seconds(0.0, t("muter.from")) or 0.0
        b = self.end.seconds(None, "To")
        if duration and b is not None:
            b = min(b, duration)
        if a < 0 or (b is not None and b <= a):
            raise ValueError("The end must be after the start.")
        return a, b

    def set(self, start: float | None, end: float | None) -> None:
        self.start.set(start)
        self.end.set(end)
