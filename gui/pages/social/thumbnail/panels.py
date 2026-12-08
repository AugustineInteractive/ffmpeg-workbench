"""Thumbnail Maker: its boxes.  Each owns its settings and hands the page a plain
value (core/ops/thumbnail.py's Look and Caption), so the page itself only joins
them up and renders.  QML reads each as ``page.parts.<box>`` (its Vars in
``.vars``)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import proc as _proc
from core import tasks
from core.i18n import Labels, t
from core.ops import thumbnail as th
from core.timecode import Timecode
from gui.kit import dialogs
from gui.kit.preview import Preview
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.kit.widgets import ChoiceBox


def fmt_time(seconds: float) -> str:
    return f"{Timecode.of(seconds):.2}"


PRESETS = {  # stable id: (width, height); (0, 0) = original size
    "yt": (1280, 720),
    "yt_hd": (1920, 1080),
    "vertical": (1080, 1920),
    "square": (1080, 1080),
    "x": (1200, 675),
    "original": (0, 0),
}

#: the sizes' names, translated
SIZE_NAMES = Labels(
    "thumbnail.size",
    {
        "yt": "YouTube (1280×720)",
        "yt_hd": "YouTube HD (1920×1080)",
        "vertical": "TikTok / Shorts (1080×1920)",
        "square": "Instagram (1080×1080)",
        "x": "X / Twitter (1200×675)",
        "original": "Original resolution",
    },
)

#: how a frame of another shape fills the size
FITS = Labels(
    "thumbnail.fits",
    {
        th.Fit.BARS: "Whole frame, black bars",
        th.Fit.FILL: "Fill, edges cropped",
        th.Fit.BLUR: "Whole frame, blurred background",
    },
)
COLOURS = ["white", "yellow", "red", "black", "cyan", "lime"]
PLACES = ["center", "top", "bottom", "top-left", "top-right"]


class FramePicker(QObject):
    """The "Frame" box: a live preview of the thumbnail itself (the export's own
    filters on the chosen frame), a slider with its time, steps of a second or a
    tenth, the full-size preview, and Suggest frames."""

    page_part = True
    changed = Signal()

    def __init__(self, *, source: Callable[[], tuple[str, float]]) -> None:
        super().__init__()
        self._source = source  # (path, duration) of the video now loaded
        self.preview = Preview()
        self.var = DoubleVar(0.0)
        self.var.trace_add("write", lambda *_: self._moved())
        self.suggestions: list[float] = []
        self._looking = False

    # QML ─────────────────────────────────────────────────────────────────────
    def _g_preview(self) -> QObject:
        return self.preview

    def _g_var(self) -> QObject:
        return self.var

    def _g_length(self) -> float:
        return self._source()[1]

    def _g_time(self) -> str:
        return fmt_time(float(self.var.get()))

    def _g_found(self) -> list[dict[str, Any]]:
        return [{"at": at, "text": fmt_time(at)} for at in self.suggestions]

    def _g_looking(self) -> bool:
        return self._looking

    view = Property(QObject, _g_preview, constant=True)  # type: ignore[assignment]
    at = Property(QObject, _g_var, constant=True)  # type: ignore[assignment]
    length = Property(float, _g_length, notify=changed)  # type: ignore[assignment]
    timeText = Property(str, _g_time, notify=changed)  # type: ignore[assignment]
    found = Property("QVariantList", _g_found, notify=changed)  # type: ignore[assignment]
    looking = Property(bool, _g_looking, notify=changed)  # type: ignore[assignment]

    # ── Moving ───────────────────────────────────────────────────────
    def load(self, path: str, duration: float) -> None:
        """A new video: the slider spans it and the preview shows it."""
        self.preview.load(path, duration, float(self.var.get()))
        self.changed.emit()

    def _moved(self) -> None:
        self.changed.emit()
        self.preview.show(float(self.var.get()))

    @Slot(float)
    def nudge(self, delta: float) -> None:
        self.var.set(max(0.0, min(float(self.var.get()) + delta, self._source()[1])))

    @Slot(float)
    def go_to(self, at: float) -> None:
        """Show the frame at *at* seconds."""
        self.var.set(max(0.0, min(at, self._source()[1])))

    # ── Suggestions ──────────────────────────────────────────────────
    @Slot()
    def suggest(self) -> None:
        """Look for good moments in the background; show each as a button."""
        path, duration = self._source()
        if not path or duration <= 0:
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return
        self._looking = True
        self.changed.emit()

        def work() -> list[float]:
            r = _proc.run(th.suggest_cmd(path, duration), timeout=600)
            return th.suggested_times(r.stderr or "")

        def done(times: list[float]) -> None:
            self._looking = False
            self.suggestions = times
            self.changed.emit()

        tasks.submit(work, on_done=done, on_error=lambda _e: done([]), name="SuggestFrames")


class SizeChoice(QObject):
    """The "Output size" box: one of the platform sizes, or the video's own, and
    how a frame of another shape fills it (*changed* after a new fit)."""

    page_part = True

    def __init__(self, changed: Callable[[], object]) -> None:
        super().__init__()
        self.var = StringVar("yt_hd")
        self.fit = ChoiceBox(FITS, th.Fit.BARS, on_change=lambda _f: changed())

    def size(self) -> tuple[int, int]:
        """(width, height); (0, 0) keeps the video's own."""
        return PRESETS.get(self.var.get(), PRESETS["original"])

    def _g_sizes(self) -> list[dict[str, str]]:
        return [{"value": k, "text": SIZE_NAMES[k]} for k in PRESETS]

    def _g_var(self) -> QObject:
        return self.var

    def _g_fit(self) -> QObject:
        return self.fit

    sizes = Property("QVariantList", _g_sizes, constant=True)  # type: ignore[assignment]
    choice = Property(QObject, _g_var, constant=True)  # type: ignore[assignment]
    fitBox = Property(QObject, _g_fit, constant=True)  # type: ignore[assignment]


class Adjustments(QObject):
    """The "Adjustments" box: brightness, contrast and saturation."""

    page_part = True

    def __init__(self) -> None:
        super().__init__()
        self.brightness = DoubleVar(0.0)
        self.contrast = DoubleVar(1.0)
        self.saturation = DoubleVar(1.0)

    def variables(self) -> tuple[DoubleVar, ...]:
        return (self.brightness, self.contrast, self.saturation)

    def _g_vars(self) -> dict[str, QObject]:
        return {
            "brightness": self.brightness,
            "contrast": self.contrast,
            "saturation": self.saturation,
        }

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]


class CaptionBox(QObject):
    """The "Text overlay" box: whether the thumbnail gets a caption, and how it
    looks (its settings grey out while "Add text" is off)."""

    page_part = True

    def __init__(self) -> None:
        super().__init__()
        self.use = BooleanVar(False)
        self.text = StringVar("")
        self.size = StringVar("64")
        self.colour = StringVar("white")
        self.place = StringVar("center")
        self.outline = BooleanVar(True)

    def caption(self) -> th.Caption | None:
        """The caption to draw, or None (off, or nothing typed)."""
        if not (self.use.get() and self.text.get().strip()):
            return None
        return th.Caption(
            text=self.text.get(),
            size=self.size.get() or "64",
            colour=self.colour.get() or "white",
            place=self.place.get(),
            outline=self.outline.get(),
        )

    def variables(self) -> tuple[StringVar | BooleanVar, ...]:
        return (self.use, self.text, self.size, self.colour, self.place, self.outline)

    def _g_vars(self) -> dict[str, QObject]:
        return {
            "use": self.use,
            "text": self.text,
            "size": self.size,
            "colour": self.colour,
            "place": self.place,
            "outline": self.outline,
        }

    def _g_lists(self) -> dict[str, list[str]]:
        return {"colours": COLOURS, "places": PLACES}

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    lists = Property("QVariantMap", _g_lists, constant=True)  # type: ignore[assignment]


class BatchChoice(QObject):
    """The "Batch" box: a frame every N seconds, into a folder."""

    page_part = True

    def __init__(self) -> None:
        super().__init__()
        self.on = BooleanVar(False)
        self.interval = StringVar("10")

    def seconds(self, duration: float) -> float | None:
        """The interval, or None when it isn't a number of seconds inside the video."""
        try:
            interval = float(self.interval.get())
        except ValueError:
            return None
        return interval if 0 < interval < max(duration, 0.1) else None

    def _g_vars(self) -> dict[str, QObject]:
        return {"on": self.on, "interval": self.interval}

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
