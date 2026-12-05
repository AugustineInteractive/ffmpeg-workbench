"""Thumbnail Maker: its panels.  Each builds its own box on the page, owns its
settings and hands the page a plain value (core/ops/thumbnail.py's Look and
Caption), so the page itself only joins them up and renders."""

from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk

from core import proc as _proc
from core import tasks
from core.i18n import Labels, t, t_or
from core.ops import thumbnail as th
from core.scaling import px
from core.timecode import Timecode
from tabs import framestep
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, add_tooltip
from tabs.kit.tktyped import on_write, set_enabled
from tabs.kit.widgets import ChoiceBox
from tabs.widgets import FramePreview

logger = logging.getLogger("crossfader.social.thumbnail")


def fmt_time(seconds: float) -> str:
    return f"{Timecode.of(seconds):.2}"


PRESETS = {  # stable id: (label, (width, height)); (0, 0) = original size
    "yt": ("YouTube (1280×720)", (1280, 720)),
    "yt_hd": ("YouTube HD (1920×1080)", (1920, 1080)),
    "vertical": ("TikTok / Shorts (1080×1920)", (1080, 1920)),
    "square": ("Instagram (1080×1080)", (1080, 1080)),
    "x": ("X / Twitter (1200×675)", (1200, 675)),
    "original": ("Original resolution", (0, 0)),
}

#: the sizes' names, translated (PRESETS keeps the English)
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


def _section(parent: tk.Misc, title: str, pady: int = 6, inner_pady: int = 8) -> tk.LabelFrame:
    box = tk.LabelFrame(
        parent,
        text=f"  {title}  ",
        padx=px(15),
        pady=px(inner_pady),
        font=(UI_FONT, 9, "bold"),
    )
    box.pack(fill="x", padx=px(20), pady=px(pady))
    return box


class FramePicker:
    """The "Frame" box: a live preview of the thumbnail itself (the export's own
    filters on the chosen frame), a slider with its time, steps of a second or a
    tenth, the full-size preview, and ✨ Suggest frames."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        source: Callable[[], tuple[str, float]],
        open_preview: Callable[[float], object],
    ) -> None:
        self._source = source  # (path, duration) of the video now loaded
        box = _section(parent, t("thumbnail.frame_section"), pady=8, inner_pady=10)
        self.preview = FramePreview(box, 320, 180, show_time=False)
        self.preview.pack(side="right", padx=px(10, 0))
        self.preview.canvas.configure(bg=CLR["bg"])
        self._build_slider(box)
        self._build_steps(box, open_preview)
        self._build_suggestions(box)

    def _build_slider(self, box: tk.Misc) -> None:
        row = tk.Frame(box)
        row.pack(fill="x", pady=px(3))
        tk.Label(
            row, text=t("thumbnail.scrub_label"), font=(UI_FONT, 10, "bold"), width=14, anchor="e"
        ).pack(side="left")
        self.var = tk.DoubleVar(value=0.0)
        self.scale = tk.Scale(
            row,
            variable=self.var,
            from_=0,
            to=100,
            resolution=0.001,
            orient="horizontal",
            length=px(420),
            bg=CLR["panel"],
            fg=CLR["fg"],
            highlightthickness=0,
            command=self._moved,
        )
        self.scale.pack(side="left", padx=px(8))
        framestep.slider(self.scale, lambda: framestep.fps_of(self._source()[0]))
        self._time_lbl = tk.Label(
            row, text="00:00.00", fg=CLR["accent"], font=(MONO_FONT, 10, "bold"), width=10
        )
        self._time_lbl.pack(side="left")

    def _build_steps(self, box: tk.Misc, open_preview: Callable[[float], object]) -> None:
        row = tk.Frame(box)
        row.pack(fill="x", pady=px(3))
        tk.Label(row, text="", width=14).pack(side="left")
        tk.Button(
            row,
            text=f"👁 {t('thumbnail.preview_button')}",
            bg=CLR["accent"],
            fg="white",
            font=(UI_FONT, 9),
            cursor="hand2",
            command=lambda: open_preview(self.var.get()),
        ).pack(side="left", padx=px(4))
        for key, width, step in (
            ("thumbnail.1s", 5, -1.0),
            ("thumbnail.0_1s", 6, -0.1),
            ("thumbnail.0_1s_2", 6, 0.1),
            ("thumbnail.1s_2", 5, 1.0),
        ):
            tk.Button(
                row,
                text=t(key),
                bg=CLR["panel"],
                fg=CLR["fg"],
                font=(UI_FONT, 9),
                width=width,
                cursor="hand2",
                command=lambda d=step: self.nudge(d),
            ).pack(side="left", padx=px(2))

    def _build_suggestions(self, box: tk.Misc) -> None:
        """✨ Suggest frames: good moments found by FFmpeg, one click away."""
        row = tk.Frame(box)
        row.pack(fill="x", pady=px(3))
        tk.Label(row, text="", width=14).pack(side="left")
        self._suggest_btn = tk.Button(
            row,
            text=t_or("thumbnail.suggest_frames", "✨ Suggest frames"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            font=(UI_FONT, 9),
            cursor="hand2",
            command=self.suggest,
        )
        self._suggest_btn.pack(side="left", padx=px(4))
        self._suggested = tk.Frame(row)
        self._suggested.pack(side="left", padx=px(4))
        self.suggestions: list[float] = []

    # ── Moving ───────────────────────────────────────────────────────
    def load(self, path: str, duration: float) -> None:
        """A new video: the slider spans it and the preview shows it."""
        self.scale.config(to=max(0.1, duration))
        self.preview.load(path, duration, float(self.var.get()))

    def _moved(self, val: str) -> None:
        try:
            self._time_lbl.config(text=fmt_time(float(val)))
            self.preview.show(float(val))
        except (ValueError, tk.TclError):
            pass

    def nudge(self, delta: float) -> None:
        pos = max(0.0, min(self.var.get() + delta, self._source()[1]))
        self.var.set(pos)
        self._time_lbl.config(text=fmt_time(pos))
        self.preview.show(pos)

    def go_to(self, at: float) -> None:
        """Show the frame at *at* seconds."""
        self.var.set(max(0.0, min(at, self._source()[1])))
        self._moved(str(self.var.get()))

    # ── Suggestions ──────────────────────────────────────────────────
    def suggest(self) -> None:
        """Look for good moments in the background; show each as a button."""
        path, duration = self._source()
        if not path or duration <= 0:
            messagebox.showwarning(
                t("common.warning"), t("common.no_input"), parent=self.scale.winfo_toplevel()
            )
            return
        self._suggest_btn.config(state="disabled", text=t_or("thumbnail.looking", "Looking…"))

        def work() -> list[float]:
            r = _proc.run(th.suggest_cmd(path, duration), timeout=600)
            return th.suggested_times(r.stderr or "")

        def done(times: list[float]) -> None:
            self._suggest_btn.config(
                state="normal", text=t_or("thumbnail.suggest_frames", "✨ Suggest frames")
            )
            self._show_suggestions(times)

        tasks.submit(work, on_done=done, on_error=lambda _e: done([]), name="SuggestFrames")

    def _show_suggestions(self, times: list[float]) -> None:
        for child in self._suggested.winfo_children():
            child.destroy()
        self.suggestions = times
        for at in times:
            tk.Button(
                self._suggested,
                text=fmt_time(at),
                relief="flat",
                cursor="hand2",
                font=(UI_FONT, 9),
                command=lambda a=at: self.go_to(a),
            ).pack(side="left", padx=px(1))


#: how a frame of another shape fills the size
FITS = Labels(
    "thumbnail.fits",
    {
        th.Fit.BARS: "Whole frame, black bars",
        th.Fit.FILL: "Fill, edges cropped",
        th.Fit.BLUR: "Whole frame, blurred background",
    },
)


class SizeChoice:
    """The "Output size" box: one of the platform sizes, or the video's own,
    and how a frame of another shape fills it (*changed* after a new fit)."""

    def __init__(self, parent: tk.Misc, changed: Callable[[], object]) -> None:
        box = _section(parent, t("thumbnail.output_size_section"))
        self.var = tk.StringVar(value="yt_hd")
        row = tk.Frame(box)
        row.pack(fill="x")
        for key, (label, _wh) in PRESETS.items():
            tk.Radiobutton(
                row,
                text=SIZE_NAMES.get(key, label),
                variable=self.var,
                value=key,
                font=(UI_FONT, 9),
            ).pack(anchor="w")
        fit_row = tk.Frame(box)
        fit_row.pack(fill="x", pady=px(4, 0))
        tk.Label(fit_row, text=t("thumbnail.fit_label"), font=(UI_FONT, 10)).pack(side="left")
        self.fit = ChoiceBox(fit_row, FITS, th.Fit.BARS, width=30, on_change=lambda _f: changed())
        self.fit.pack(side="left", padx=px(6))
        add_tooltip(self.fit, t("thumbnail.fit_tip"))

    def size(self) -> tuple[int, int]:
        """(width, height); (0, 0) keeps the video's own."""
        return PRESETS.get(self.var.get(), PRESETS["original"])[1]


class Adjustments:
    """The "Adjustments" box: brightness, contrast and saturation."""

    def __init__(self, parent: tk.Misc) -> None:
        box = _section(parent, t("thumbnail.adjustments_section"))
        row = tk.Frame(box)
        row.pack(fill="x", pady=px(2))
        self.brightness = self._slider(
            row, "thumbnail.brightness_label", (0.0, -0.5, 0.5, 0.02), first=True
        )
        self.contrast = self._slider(row, "thumbnail.contrast_label", (1.0, 0.5, 2.0, 0.05))
        self.saturation = self._slider(row, "thumbnail.saturation_label", (1.0, 0.0, 3.0, 0.05))

    @staticmethod
    def _slider(
        row: tk.Misc, key: str, scale: tuple[float, float, float, float], *, first: bool = False
    ) -> tk.DoubleVar:
        """A labelled slider; *scale* is (start, lowest, highest, step)."""
        value, lo, hi, step = scale
        if first:  # lined up with the labels of the boxes above
            tk.Label(row, text=t(key), font=(UI_FONT, 10), width=12, anchor="e").pack(side="left")
        else:
            tk.Label(row, text=t(key), font=(UI_FONT, 10)).pack(side="left", padx=px(12, 0))
        var = tk.DoubleVar(value=value)
        tk.Scale(
            row,
            variable=var,
            from_=lo,
            to=hi,
            resolution=step,
            orient="horizontal",
            length=px(150),
            bg=CLR["panel"],
            fg=CLR["fg"],
            highlightthickness=0,
        ).pack(side="left", padx=px(4))
        return var

    def variables(self) -> tuple[tk.Variable, ...]:
        return (self.brightness, self.contrast, self.saturation)


class CaptionBox:
    """The "Text overlay" box: whether the thumbnail gets a caption, and how it
    looks (its settings grey out while "Add text" is off)."""

    def __init__(self, parent: tk.Misc) -> None:
        box = _section(parent, t("thumbnail.text_overlay_section"))
        self.use = tk.BooleanVar(value=False)
        tk.Checkbutton(
            box, text=t("thumbnail.add_text_checkbox"), variable=self.use, font=(UI_FONT, 10)
        ).pack(anchor="w")
        first = tk.Frame(box)
        first.pack(fill="x", pady=px(3))
        tk.Label(
            first, text=t("thumbnail.text_label"), font=(UI_FONT, 10), width=10, anchor="e"
        ).pack(side="left")
        self.text = tk.StringVar(value="")
        tk.Entry(first, textvariable=self.text, width=40, relief="flat", font=(UI_FONT, 11)).pack(
            side="left", padx=px(6)
        )
        second = tk.Frame(box)
        second.pack(fill="x", pady=px(3))
        self._build_style(second)
        self.rows = (first, second)
        on_write(self.use, self._sync)
        self._sync()

    def _build_style(self, row: tk.Misc) -> None:
        tk.Label(
            row, text=t("thumbnail.text_size_label"), font=(UI_FONT, 10), width=10, anchor="e"
        ).pack(side="left")
        self.size = tk.StringVar(value="64")
        tk.Entry(row, textvariable=self.size, width=5, relief="flat", font=(UI_FONT, 10)).pack(
            side="left", padx=px(6)
        )
        self.colour = self._choice(
            row,
            "thumbnail.text_color_label",
            "white",
            ["white", "yellow", "red", "black", "cyan", "lime"],
            10,
        )
        self.place = self._choice(
            row,
            "thumbnail.text_position_label",
            "center",
            ["center", "top", "bottom", "top-left", "top-right"],
            12,
        )
        self.outline = tk.BooleanVar(value=True)
        tk.Checkbutton(
            row, text=t("thumbnail.stroke_checkbox"), variable=self.outline, font=(UI_FONT, 10)
        ).pack(side="left", padx=px(12))

    @staticmethod
    def _choice(row: tk.Misc, key: str, value: str, values: list[str], width: int) -> tk.StringVar:
        tk.Label(row, text=t(key), font=(UI_FONT, 10)).pack(side="left", padx=px(12, 0))
        var = tk.StringVar(value=value)
        ttk.Combobox(row, textvariable=var, width=width, values=values, state="readonly").pack(
            side="left", padx=px(6)
        )
        return var

    def _sync(self) -> None:
        set_enabled(self.use.get(), *self.rows)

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

    def variables(self) -> tuple[tk.Variable, ...]:
        return (self.use, self.text, self.size, self.colour, self.place, self.outline)


class BatchChoice:
    """The "Batch" box: a frame every N seconds, into a folder (the interval greys
    out while it's off)."""

    def __init__(self, parent: tk.Misc) -> None:
        box = _section(parent, t("thumbnail.batch_section"))
        row = tk.Frame(box)
        row.pack(fill="x")
        self.on = tk.BooleanVar(value=False)
        tk.Checkbutton(
            row, text=t("thumbnail.extract_every_label"), variable=self.on, font=(UI_FONT, 10)
        ).pack(side="left")
        self.interval = tk.StringVar(value="10")
        self.interval_box = tk.Frame(row)
        self.interval_box.pack(side="left")
        tk.Entry(
            self.interval_box,
            textvariable=self.interval,
            width=5,
            relief="flat",
            font=(UI_FONT, 10),
        ).pack(side="left", padx=px(4))
        tk.Label(
            self.interval_box,
            text=t("thumbnail.seconds_to_folder_hint"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 9),
        ).pack(side="left")

    def seconds(self, duration: float) -> float | None:
        """The interval, or None when it isn't a number of seconds inside the video."""
        try:
            interval = float(self.interval.get())
        except ValueError:
            return None
        return interval if 0 < interval < max(duration, 0.1) else None
