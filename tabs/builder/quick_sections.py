"""Quick adjustments (tabs/builder/basic.py): its sections.  Each is switched on by
its heading, builds its own settings and hands the page its part of the recipe
(core/ops/all_in_one.py) - or nothing while it is off."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import ttk
from typing import Any, cast

from core.i18n import Choices, t, t_or
from core.ops import all_in_one as aio
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.time_fields import RangePicker
from tabs.kit.tktyped import on_write, set_enabled

#: size presets: what the drop-down shows -> (width, height); None = type your own
RES_PRESETS: Choices[tuple[int, int] | None] = Choices(
    "all_in_one.res_presets",
    {
        "7680x4320 (8K)": (7680, 4320),
        "3840x2160 (4K UHD)": (3840, 2160),
        "2560x1440 (QHD/2K)": (2560, 1440),
        "1920x1080 (Full HD)": (1920, 1080),
        "1280x720 (HD)": (1280, 720),
        "854x480 (SD)": (854, 480),
        "640x360 (360p)": (640, 360),
        "Custom…": None,
    },
)
SCALE_ALGO = Choices(
    "all_in_one.scale_algo",
    {
        "Lanczos (best downscale)": "lanczos",
        "Lanczos4 (best upscale)": "lanczos",  # Changed from lanczos4 for compatibility
        "Bicubic": "bicubic",
        "Bilinear (fastest)": "bilinear",
        "Nearest (pixel art)": "neighbor",
    },
)
FPS_VALS = ["23.976", "24", "25", "29.97", "30", "48", "50", "59.94", "60", "120"]
TEXT_POSITIONS = Choices(
    "all_in_one.text_positions",
    {  # (x, y) drawtext expressions; margins scale with the frame
        "Bottom Centre": ("(w-text_w)/2", "h-text_h-h*0.04"),
        "Top Centre": ("(w-text_w)/2", "h*0.04"),
        "Bottom Left": ("w*0.03", "h-text_h-h*0.04"),
        "Bottom Right": ("w-text_w-w*0.03", "h-text_h-h*0.04"),
        "Centre": ("(w-text_w)/2", "(h-text_h)/2"),
        "Top Left": ("w*0.03", "h*0.04"),
        "Top Right": ("w-text_w-w*0.03", "h*0.04"),
    },
)


def num(var: tk.StringVar, default: float) -> float:
    try:
        return float(var.get())
    except ValueError:
        return default


# ── Small UI helpers ─────────────────────────────────────────────────────────


def lbl(parent: tk.Misc, text: str, bold: bool = False, dim: bool = False) -> tk.Label:
    fg = CLR["fgdim"] if dim else CLR["fg"]
    font = (UI_FONT, 9, "bold") if bold else (UI_FONT, 9)
    return tk.Label(parent, text=text, bg=CLR["bg"], fg=fg, font=font)


def entry(parent: tk.Misc, var: tk.StringVar, width: int = 10) -> tk.Entry:
    return tk.Entry(
        parent,
        textvariable=var,
        width=width,
        bg=CLR["panel"],
        fg=CLR["fg"],
        insertbackground=CLR["fg"],
        relief="flat",
        bd=px(4),
    )


def combo(
    parent: tk.Misc, var: tk.StringVar, values: list[str], width: int = 18, state: str = "readonly"
) -> ttk.Combobox:
    return ttk.Combobox(parent, textvariable=var, values=values, state=state, width=width)


def spin(
    parent: tk.Misc, var: tk.StringVar, from_: float, to: float, inc: float = 0.5, width: int = 7
) -> tk.Spinbox:
    return tk.Spinbox(
        parent,
        from_=from_,
        to=to,
        increment=inc,
        textvariable=var,
        width=width,
        bg=CLR["panel"],
        fg=CLR["fg"],
        buttonbackground=CLR["panel"],
        insertbackground=CLR["fg"],
        relief="flat",
    )


def line(parent: tk.Misc, pady: int = 3) -> tk.Frame:
    """A strip for controls laid out like a sentence ("Width [ ] Height [ ]")."""
    f = tk.Frame(parent, bg=CLR["bg"])
    f.pack(fill="x", pady=px(pady))
    return f


def tick(
    parent: tk.Misc, text: str, var: tk.BooleanVar, command: Callable[[], object]
) -> tk.Checkbutton:
    return tk.Checkbutton(
        parent,
        text=text,
        variable=var,
        bg=CLR["bg"],
        fg=CLR["fg"],
        selectcolor=CLR["panel"],
        activebackground=CLR["bg"],
        command=command,
    )


# ── The section container ────────────────────────────────────────────────────


class Section(tk.Frame):
    """
    A collapsible section with a checkbox header.
    When the checkbox is off all interior widgets are disabled (greyed out).
    Calls *on_toggle* whenever the enabled state changes.
    """

    def __init__(
        self, parent: tk.Misc, title: str, on_toggle: Callable[[], object], **kw: Any
    ) -> None:
        super().__init__(parent, bg=CLR["bg"], **kw)
        self.enabled = tk.BooleanVar(value=False)
        self._cb = on_toggle
        hdr = tk.Frame(self, bg=CLR["panel"])
        hdr.pack(fill="x")
        tk.Checkbutton(
            hdr,
            text=title,
            variable=self.enabled,
            font=(UI_FONT, 10, "bold"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            selectcolor=CLR.get("sb_active", "#333333"),
            activebackground=CLR["panel"],
            command=self._toggled,
        ).pack(side="left", padx=px(10), pady=px(6))
        self.body = tk.Frame(self, bg=CLR["bg"], padx=px(16), pady=px(6))
        self.body.pack(fill="x")
        self._set_body_state("disabled")
        self.pack(fill="x", pady=px(1))

    def get(self) -> bool:
        return self.enabled.get()

    def _toggled(self) -> None:
        self._set_body_state("normal" if self.enabled.get() else "disabled")
        self._cb()

    def follow_tick(self) -> None:
        """From now on (the settings built) they grey out whenever the section is
        off - however it is switched, a recipe loading it included."""
        on_write(self.enabled, lambda: self._set_body_state("normal" if self.get() else "disabled"))
        self._set_body_state("normal" if self.get() else "disabled")

    def set_enabled(self, on: bool) -> None:
        """Tick (or untick) the section without notifying anyone."""
        self.enabled.set(on)
        self._set_body_state("normal" if on else "disabled")

    def _set_body_state(self, state: str) -> None:
        fg = CLR["fg"] if state == "normal" else CLR["fgdim"]
        self._walk(self.body, state, fg)

    def _walk(self, widget: tk.Misc, state: str, fg: str) -> None:
        cls = widget.winfo_class()
        try:
            if cls in ("Entry", "Spinbox", "Button", "Checkbutton", "Radiobutton"):
                widget["state"] = state
            if cls in ("Label",):
                widget["fg"] = fg
            if cls == "TCombobox":  # its own read-only flag stays (a box you type in stays one)
                set_enabled(state == "normal", widget)
        except tk.TclError:
            pass
        for child in widget.winfo_children():
            self._walk(child, state, fg)

    def _watch(self, *variables: tk.Variable) -> None:
        for var in variables:
            on_write(var, lambda: self._cb())


# ── The sections ─────────────────────────────────────────────────────────────


class TrimSection(Section):
    """✂ From and to."""

    def __init__(
        self, parent: tk.Misc, changed: Callable[[], object], source: Callable[[], str]
    ) -> None:
        super().__init__(parent, t("all_in_one.trim"), changed)
        r = line(self.body)
        lbl(r, t("frame_extractor.from")).pack(side="left")
        self.range = RangePicker(
            r,
            start="0.0",
            end_hint=t_or(
                "hint.blank_to_the_end_of_the_video", "(blank = to the end of the video)"
            ),
            source=source,
            on_change=changed,
        )
        self.range.pack(side="left", padx=px(6))

    def span(self, notes: list[str]) -> tuple[float, float | None]:
        """(start, end) in seconds; the whole video while off."""
        if not self.get():
            return 0.0, None
        start, end = 0.0, None
        try:
            start = max(0.0, self.range.start.seconds(0.0) or 0.0)
        except ValueError:
            notes.append("trim start is not a time")
        try:
            end = self.range.end.seconds()
        except ValueError:
            notes.append("trim end is not a time")
        if end is not None and end <= start:
            notes.append("trim end must be after the start")
            end = None
        return start, end


class ScaleSection(Section):
    """📐 A new size: a preset or typed, how it's scaled, and black bars or not."""

    def __init__(self, parent: tk.Misc, changed: Callable[[], object]) -> None:
        super().__init__(parent, t("all_in_one.scale_resolution"), changed)
        self.preset = tk.StringVar(value=RES_PRESETS.label("1920x1080 (Full HD)"))
        self.width = tk.StringVar(value="1920")
        self.height = tk.StringVar(value="1080")
        self.algo = tk.StringVar(value=next(iter(SCALE_ALGO.keys())))
        self.pad = tk.BooleanVar(value=False)
        self._watch(self.preset, self.width, self.height, self.algo)
        self._watch(self.pad)
        r1 = line(self.body)
        lbl(r1, t("common.preset")).pack(side="left")
        cb = combo(r1, self.preset, list(RES_PRESETS), width=24)
        cb.pack(side="left", padx=px(6))
        cb.bind("<<ComboboxSelected>>", self._preset_chosen)
        lbl(r1, "  W:").pack(side="left")
        entry(r1, self.width, 6).pack(side="left", padx=px(3))
        lbl(r1, "H:").pack(side="left")
        entry(r1, self.height, 6).pack(side="left", padx=px(3))
        lbl(r1, t("all_in_one.1_auto_aspect"), dim=True).pack(side="left", padx=px(6))
        r2 = line(self.body)
        lbl(r2, t("loudness.algorithm_label")).pack(side="left")
        combo(r2, self.algo, list(SCALE_ALGO.keys()), width=26).pack(side="left", padx=px(6))
        tick(r2, t("all_in_one.pad_to_exact_size_adds_black_bars"), self.pad, changed).pack(
            side="left", padx=px(10)
        )

    def _preset_chosen(self, *_: object) -> None:
        size = RES_PRESETS.get(self.preset.get())
        if size is not None:
            self.width.set(str(size[0]))
            self.height.set(str(size[1]))
        self._cb()

    def value(self) -> aio.Scale | None:
        if not self.get():
            return None
        return aio.Scale(
            self.width.get() or "1920",
            self.height.get() or "1080",
            SCALE_ALGO.get(self.algo.get(), "lanczos"),
            self.pad.get(),
        )


class FpsSection(Section):
    """🎬 A new frame rate."""

    def __init__(self, parent: tk.Misc, changed: Callable[[], object]) -> None:
        super().__init__(parent, t("all_in_one.frame_rate"), changed)
        self.fps = tk.StringVar(value="30")
        self._watch(self.fps)
        r = line(self.body)
        lbl(r, t("fps.target_fps_label")).pack(side="left")
        combo(r, self.fps, FPS_VALS, width=8, state="normal").pack(side="left", padx=px(6))
        lbl(r, t("all_in_one.or_type_any_value"), dim=True).pack(side="left", padx=px(4))

    def value(self) -> str | None:
        return self.fps.get() if self.get() else None


class RotateSection(Section):
    """🔄 Turn and mirror."""

    def __init__(self, parent: tk.Misc, changed: Callable[[], object]) -> None:
        super().__init__(parent, t("all_in_one.rotate_flip"), changed)
        self.rotate = tk.StringVar(value="0")
        self.flip_h = tk.BooleanVar(value=False)
        self.flip_v = tk.BooleanVar(value=False)
        self._watch(self.rotate, self.flip_h, self.flip_v)
        r = line(self.body)
        lbl(r, t("all_in_one.rotation")).pack(side="left")
        for val, label in [("0", "None"), ("90", "90° CW"), ("180", "180°"), ("270", "90° CCW")]:
            tk.Radiobutton(
                r,
                text=label,
                variable=self.rotate,
                value=val,
                bg=CLR["bg"],
                fg=CLR["fg"],
                selectcolor=CLR["panel"],
                activebackground=CLR["bg"],
                command=changed,
            ).pack(side="left", padx=px(8))
        r2 = line(self.body)
        tick(r2, t("all_in_one.flip_horizontal_mirror"), self.flip_h, changed).pack(
            side="left", padx=px(4)
        )
        tick(r2, t("all_in_one.flip_vertical"), self.flip_v, changed).pack(side="left", padx=px(20))

    def value(self) -> tuple[str, bool, bool]:
        """(rotation, flip horizontally, flip vertically)."""
        on = self.get()
        return (
            self.rotate.get() if on else "0",
            on and self.flip_h.get(),
            on and self.flip_v.get(),
        )


class SpeedSection(Section):
    """⚡ Faster or slower, keeping the voice's pitch or not."""

    def __init__(self, parent: tk.Misc, changed: Callable[[], object]) -> None:
        super().__init__(parent, t("all_in_one.speed"), changed)
        self.speed = tk.StringVar(value="2.0")
        self.keep_pitch = tk.BooleanVar(value=True)
        self._watch(self.speed, self.keep_pitch)
        r = line(self.body)
        lbl(r, t("speed_ramp.speed_multiplier_label")).pack(side="left")
        spin(r, self.speed, 0.05, 16, 0.25, width=6).pack(side="left", padx=px(6))
        lbl(r, t("all_in_one.0_5_half_speed_2_0_double"), dim=True).pack(side="left", padx=px(6))
        r2 = line(self.body)
        tick(r2, t("all_in_one.preserve_audio_pitch_atempo"), self.keep_pitch, changed).pack(
            side="left", padx=px(4)
        )
        lbl(r2, t("all_in_one.when_off_audio_speeds_up_slows_down"), dim=True).pack(
            side="left", padx=px(6)
        )

    def factor(self, notes: list[str]) -> float:
        if not self.get():
            return 1.0
        try:
            return max(0.05, min(float(self.speed.get()), 64.0))
        except ValueError:
            notes.append("speed is not a number")
            return 1.0


class ColourSection(Section):
    """🎨 Brightness, contrast, saturation, gamma and hue."""

    def __init__(self, parent: tk.Misc, changed: Callable[[], object]) -> None:
        super().__init__(parent, t("all_in_one.color_image"), changed)
        self.brightness = self._value("0.00")
        self.contrast = self._value("1.00")
        self.saturation = self._value("1.00")
        self.gamma = self._value("1.00")
        self.hue = self._value("0")
        for label, var, lo, hi, inc in (
            ("Brightness:", self.brightness, -1.0, 1.0, 0.05),
            ("Contrast:", self.contrast, 0.1, 3.0, 0.05),
            ("Saturation:", self.saturation, 0.0, 3.0, 0.05),
            ("Gamma:", self.gamma, 0.1, 5.0, 0.05),
            ("Hue shift°:", self.hue, -180, 180, 5.0),
        ):
            r = line(self.body, pady=2)
            lbl(r, label, bold=True).pack(side="left")
            tk.Scale(
                r,
                variable=cast("tk.DoubleVar", var),  # Tk keeps the number as text either way
                from_=lo,
                to=hi,
                resolution=inc,
                orient="horizontal",
                length=px(280),
                bg=CLR["bg"],
                fg=CLR["fg"],
                highlightthickness=0,
                command=partial(self._moved, var),
            ).pack(side="left", padx=px(6))
            lbl(r, "", dim=True).pack(side="left")  # spacer
        r5 = line(self.body, pady=2)
        tk.Button(
            r5,
            text=t("all_in_one.reset_all_to_defaults"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            command=self.reset,
        ).pack(side="left")

    def _value(self, default: str) -> tk.StringVar:
        var = tk.StringVar(value=str(default))
        self._watch(var)
        return var

    def _moved(self, var: tk.StringVar, value: str) -> None:
        var.set(f"{float(value):.2f}")
        self._cb()

    def reset(self) -> None:
        self.brightness.set("0.00")
        self.contrast.set("1.00")
        self.saturation.set("1.00")
        self.gamma.set("1.00")
        self.hue.set("0")
        self._cb()

    def value(self) -> aio.Colour | None:
        if not self.get():
            return None
        try:
            return aio.Colour(
                *(
                    float(v.get())
                    for v in (self.brightness, self.contrast, self.saturation, self.gamma, self.hue)
                )
            )
        except ValueError:
            return aio.Colour()


class DenoiseSection(Section):
    """🌫 Less grain: which filter and how hard."""

    def __init__(self, parent: tk.Misc, changed: Callable[[], object]) -> None:
        super().__init__(parent, t("all_in_one.denoise"), changed)
        self.algo = tk.StringVar(value="hqdn3d")
        self.strength = tk.StringVar(value="Medium")
        self._watch(self.algo, self.strength)
        r = line(self.body)
        lbl(r, t("loudness.algorithm_label")).pack(side="left")
        for val, name in [("hqdn3d", "HQDN3D (fast)"), ("nlmeans", "NLMeans (quality)")]:
            tk.Radiobutton(
                r,
                text=name,
                variable=self.algo,
                value=val,
                bg=CLR["bg"],
                fg=CLR["fg"],
                selectcolor=CLR["panel"],
                activebackground=CLR["bg"],
                command=changed,
            ).pack(side="left", padx=px(10))
        r2 = line(self.body)
        lbl(r2, t("sharpen.strength_label")).pack(side="left")
        combo(r2, self.strength, ["Light", "Medium", "Strong", "Aggressive"], width=12).pack(
            side="left", padx=px(6)
        )

    def value(self) -> tuple[str, str] | None:
        return (self.algo.get(), self.strength.get()) if self.get() else None


class SharpenSection(Section):
    """🔪 Sharper detail: the kernel's size and how much."""

    def __init__(self, parent: tk.Misc, changed: Callable[[], object]) -> None:
        super().__init__(parent, t("all_in_one.sharpen"), changed)
        self.size = tk.StringVar(value="5")
        self.amount = tk.StringVar(value="1.0")
        self._watch(self.size, self.amount)
        r = line(self.body)
        lbl(r, t("all_in_one.kernel_size_odd")).pack(side="left")
        combo(r, self.size, ["3", "5", "7"], width=4).pack(side="left", padx=px(6))
        lbl(r, t("all_in_one.amount_luma")).pack(side="left")
        spin(r, self.amount, 0.1, 5.0, 0.1, width=5).pack(side="left", padx=px(6))
        lbl(r, t("all_in_one.0_5_subtle_1_0_standard_2"), dim=True).pack(side="left", padx=px(6))

    def value(self) -> tuple[int, float] | None:
        if not self.get():
            return None
        try:
            return int(self.size.get()) | 1, float(self.amount.get())
        except ValueError:
            return 5, 1.0


class AudioSection(Section):
    """🔊 Volume and loudness."""

    def __init__(self, parent: tk.Misc, changed: Callable[[], object]) -> None:
        super().__init__(parent, t("all_in_one.audio_processing"), changed)
        self.volume_on = tk.BooleanVar(value=False)
        self.volume = tk.StringVar(value="1.5")
        self.loudness_on = tk.BooleanVar(value=False)
        self.loudness_target = tk.StringVar(value="-23")
        self._watch(self.volume_on, self.volume, self.loudness_on, self.loudness_target)
        r1 = line(self.body)
        tick(r1, t("all_in_one.adjust_volume"), self.volume_on, changed).pack(side="left")
        spin(r1, self.volume, 0.05, 10, 0.05, width=5).pack(side="left", padx=px(6))
        lbl(r1, t("all_in_one.1_0_no_change_2_0_double"), dim=True).pack(side="left", padx=px(4))
        r2 = line(self.body)
        tick(r2, t("all_in_one.loudness_normalise_to"), self.loudness_on, changed).pack(side="left")
        combo(
            r2, self.loudness_target, ["-14", "-16", "-18", "-23", "-24"], width=5, state="normal"
        ).pack(side="left", padx=px(4))
        lbl(r2, t("all_in_one.lufs_youtube_14_broadcast_23"), dim=True).pack(
            side="left", padx=px(4)
        )

    def gain(self) -> float | None:
        return num(self.volume, 1.0) if self.get() and self.volume_on.get() else None

    def loudness(self) -> str | None:
        return self.loudness_target.get() if self.get() and self.loudness_on.get() else None


class TextSection(Section):
    """💬 A caption: what it says, its size, colour and place, and when it shows."""

    def __init__(
        self, parent: tk.Misc, changed: Callable[[], object], source: Callable[[], str]
    ) -> None:
        super().__init__(parent, t("all_in_one.text_watermark_overlay"), changed)
        self.text = tk.StringVar(value="@YourChannel")
        self.size = tk.StringVar(value="42")
        self.colour = tk.StringVar(value="white")
        self.place = tk.StringVar(value=TEXT_POSITIONS.label("Bottom Right"))
        self._watch(self.text, self.size, self.colour, self.place)
        r1 = line(self.body)
        lbl(r1, t("intro_maker.text_label")).pack(side="left")
        entry(r1, self.text, 34).pack(side="left", padx=px(6))
        lbl(r1, t("slideshow.size")).pack(side="left")
        spin(r1, self.size, 8, 200, 2, width=5).pack(side="left", padx=px(4))
        lbl(r1, t("all_in_one.colour")).pack(side="left")
        combo(r1, self.colour, ["white", "yellow", "red", "cyan", "black", "orange"], width=8).pack(
            side="left", padx=px(4)
        )
        r2 = line(self.body)
        lbl(r2, t("side_by_side.label_position_label")).pack(side="left")
        combo(r2, self.place, list(TEXT_POSITIONS.keys()), width=14).pack(side="left", padx=px(6))
        lbl(r2, t("all_in_one.show_from")).pack(side="left")
        self.shown = RangePicker(
            r2,
            end_hint=t_or("hint.blank_to_the_end", "(blank = to the end)"),
            source=source,
            on_change=changed,
        )
        self.shown.pack(side="left", padx=px(4))
        self._folder: str | None = None  # where the caption's text file goes

    def caption(self, notes: list[str]) -> aio.Caption | None:
        if not self.get() or not self.text.get().strip():
            return None
        if self._folder is None:
            from core.paths import temp_dir

            self._folder = temp_dir("allinone_")
        textfile = os.path.join(self._folder, "caption.txt")
        with open(textfile, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(self.text.get())
        enable = None
        try:
            st = self.shown.start.seconds(0.0) or 0.0
            until = self.shown.end.seconds()
            if until is not None:
                enable = f"between(t,{st:.3f},{until:.3f})"
            elif st > 0:
                enable = f"gte(t,{st:.3f})"
        except ValueError:
            notes.append("text times are not valid times")
        return aio.Caption(
            textfile,
            TEXT_POSITIONS.get(self.place.get(), TEXT_POSITIONS["Bottom Right"]),
            (self.size.get() or "42").strip(),
            self.colour.get() or "white",
            enable,
        )


class FadeSection(Section):
    """🌅 Fading in and out, with the sound or not."""

    def __init__(self, parent: tk.Misc, changed: Callable[[], object]) -> None:
        super().__init__(parent, t("all_in_one.fade_in_fade_out"), changed)
        self.fade_in_on = tk.BooleanVar(value=False)
        self.fade_in = tk.StringVar(value="1.5")
        self.fade_out_on = tk.BooleanVar(value=False)
        self.fade_out = tk.StringVar(value="2.0")
        self.with_sound = tk.BooleanVar(value=True)
        self._watch(self.fade_in_on, self.fade_in, self.fade_out_on, self.fade_out, self.with_sound)
        r1 = line(self.body)
        tick(r1, t("all_in_one.fade_in_duration_s"), self.fade_in_on, changed).pack(side="left")
        spin(r1, self.fade_in, 0.2, 10, 0.5, width=5).pack(side="left", padx=px(6))
        r2 = line(self.body)
        tick(r2, t("all_in_one.fade_out_duration_s"), self.fade_out_on, changed).pack(side="left")
        spin(r2, self.fade_out, 0.2, 10, 0.5, width=5).pack(side="left", padx=px(6))
        lbl(r2, t("all_in_one.requires_source_duration_to_be_loaded"), dim=True).pack(
            side="left", padx=px(6)
        )
        r3 = line(self.body)
        tick(r3, t("all_in_one.also_fade_audio_in_out"), self.with_sound, changed).pack(side="left")

    def value(self) -> aio.Fades | None:
        if not self.get():
            return None
        return aio.Fades(
            num(self.fade_in, 1.5) if self.fade_in_on.get() else None,
            num(self.fade_out, 2.0) if self.fade_out_on.get() else None,
            self.with_sound.get(),
        )
