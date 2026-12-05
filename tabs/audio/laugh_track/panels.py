"""Laugh Track Remover: its two engines' panels.  Each builds its box (the page
shows one at a time), owns its settings and hands the page what it needs: the AI
box the separator program and model, the FFmpeg box a core.ops.laugh_track.Cleanup."""

from __future__ import annotations

import glob
import os
import sys
import tkinter as tk
from collections.abc import Callable

from core.hardware import detect_gpu, find_binary
from core.i18n import t
from core.ops import laugh_track as lt
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit.time_fields import RangePicker
from tabs.kit.tktyped import linked_scrollbar

#: an audio-separator.exe the person copied into the app's tabs/bin folder (only
#: looked for: an installed app's folder can't be written to)
_COPIED_EXE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "bin",
    "audio-separator.exe",
)


def _install_notes() -> str:
    """How to install the separator, for the graphics card this machine has."""
    gpu_type = detect_gpu()
    if gpu_type == "nvidia":
        install_cmds = (
            "1. Install the Nvidia CUDA version of PyTorch (Run in terminal):\n"
            "   pip uninstall torch -y\n"
            "   pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121\n\n"
            "2. Install the AI separator tool:\n"
            "   pip install audio-separator[gpu]"
        )
    elif gpu_type == "amd":
        install_cmds = (
            "1. Install the AMD DirectML version of PyTorch (Run in terminal):\n"
            "   pip uninstall torch -y\n"
            "   pip install torch-directml\n\n"
            "2. Install the AI separator tool for AMD:\n"
            "   pip install audio-separator[env]\n"
            "   pip install onnxruntime-directml"
        )
    else:
        install_cmds = (
            "1. Install the standard CPU version of PyTorch (Run in terminal):\n"
            "   pip uninstall torch -y\n"
            "   pip install torch torchvision torchaudio\n\n"
            "2. Install the AI separator tool:\n"
            "   pip install audio-separator[cpu]"
        )
    return (
        "To use this experimental AI engine, you must install the required packages:\n\n"
        f"{install_cmds}\n\n"
        "3. (Optional) For maximum stability, locate the generated 'audio-separator.exe'\n"
        "   and copy it directly into this application's /bin/ folder."
    )


def find_separator() -> str | None:
    """The audio-separator program: a copy in the app's folder, the app's own tools,
    the PATH, then where pip puts scripts."""
    if os.environ.get("CROSSFADER_NO_AI_TEST") == "1":  # development: act as if missing
        return None
    if os.path.exists(_COPIED_EXE):
        return _COPIED_EXE
    found = find_binary("audio-separator")
    if found:
        return found
    search_dirs = [
        os.path.join(os.path.dirname(sys.executable), "Scripts"),
        os.path.join(os.path.dirname(sys.executable), "bin"),
    ]
    if os.name == "nt":  # pip --user and the Microsoft Store's Python
        localappdata = os.environ.get("LOCALAPPDATA", "")
        appdata = os.environ.get("APPDATA", "")
        if localappdata:
            search_dirs.extend(
                glob.glob(
                    os.path.join(
                        localappdata,
                        "Packages",
                        "PythonSoftware*",
                        "LocalCache",
                        "local-packages",
                        "Python3*",
                        "Scripts",
                    )
                )
            )
        if appdata:
            search_dirs.extend(glob.glob(os.path.join(appdata, "Python", "Python3*", "Scripts")))
    exe_name = "audio-separator.exe" if os.name == "nt" else "audio-separator"
    for d in search_dirs:
        candidate = os.path.join(d, exe_name)
        if os.path.exists(candidate):
            return candidate
    return None


class AiEngine:
    """The experimental AI box: whether the separator is installed (and how to
    install it if not), and which model separates the laughter."""

    def __init__(self, container: tk.Misc) -> None:
        self.box = tk.LabelFrame(
            container,
            text=f"  {t('laugh_track.ai_experimental_option')}  ",
            padx=px(15),
            pady=px(10),
            font=(UI_FONT, 9, "bold"),
            fg=CLR.get("accent", "#0078D7"),
        )
        self._status = tk.Label(
            self.box, text=t("laugh_track.checking_for_ai_tools"), font=(UI_FONT, 10, "bold")
        )
        self._status.pack(anchor="w", pady=px(0, 5))
        self._instructions = tk.Frame(self.box)
        self._build_instructions()
        self._model_row = tk.Frame(self.box)
        tk.Label(self._model_row, text=t("common.model"), font=(UI_FONT, 10)).pack(
            side="left", pady=px(5)
        )
        self.model = tk.StringVar(value="mel_band_roformer_crowd_aufr33_viperx_sdr_8.7144.ckpt")
        tk.Entry(self._model_row, textvariable=self.model, width=50, font=(MONO_FONT, 10)).pack(
            side="left", padx=px(8), pady=px(5)
        )
        tk.Label(
            self._model_row,
            text=t("laugh_track.requires_internet_on_first_run"),
            fg=CLR.get("fgdim", "#888888"),
            font=(UI_FONT, 9),
        ).pack(side="left", pady=px(5))

    def _build_instructions(self) -> None:
        notes = _install_notes()
        holder = tk.Frame(self._instructions, bg=CLR.get("panel", "#222222"))
        holder.pack(anchor="w", pady=px(5))
        txt = tk.Text(
            holder,
            height=7,
            width=86,
            bg=CLR.get("panel", "#222222"),
            fg=CLR.get("fg", "#FFFFFF"),
            font=(MONO_FONT, 9),
            relief="flat",
        )
        txt.insert("1.0", notes)
        txt.config(state="disabled")
        txt.pack(side="left")
        linked_scrollbar(holder, txt).pack(side="right", fill="y")
        tk.Button(
            self._instructions,
            text=t("laugh_track.i_have_installed_the_tools_check_again"),
            bg=CLR.get("panel", "#222222"),
            fg=CLR.get("fg", "#FFFFFF"),
            font=(UI_FONT, 9),
            cursor="hand2",
            command=self.check,
        ).pack(anchor="w", pady=px(5))

    def check(self) -> None:
        """Show the model choice when the separator is there, else how to install it."""
        if find_separator():
            self._status.config(
                text=t("laugh_track.ai_tools_detected_ready"), fg=CLR.get("green", "#4CAF50")
            )
            self._instructions.pack_forget()
            self._model_row.pack(fill="x", pady=px(5))
        else:
            self._status.config(text=t("laugh_track.ai_tools_missing"), fg="red")
            self._model_row.pack_forget()
            self._instructions.pack(fill="x", pady=px(5))


class _Step:
    """One of the FFmpeg box's steps: a tick box heading and, while ticked, its settings."""

    def __init__(self, box: tk.Misc, title: str, on: bool, toggled: Callable[[], object]) -> None:
        self.use = tk.BooleanVar(value=on)
        self.header = tk.Frame(box)
        self.header.pack(fill="x", pady=px(0, 2))
        tk.Checkbutton(
            self.header,
            text=title,
            variable=self.use,
            font=(UI_FONT, 10, "bold"),
            command=toggled,
        ).pack(side="left")
        self.settings = tk.Frame(box)

    def line(self, pady: int = 2) -> tk.Frame:
        """A line of this step's settings."""
        line = tk.Frame(self.settings)
        line.pack(fill="x", pady=px(pady))
        return line


def _label(row: tk.Misc, key: str) -> None:
    tk.Label(row, text=t(key), width=18, anchor="e").pack(side="left")


def _slider(row: tk.Misc, var: tk.DoubleVar, lo: float, hi: float, step: float) -> None:
    tk.Scale(row, variable=var, from_=lo, to=hi, resolution=step, orient="horizontal").pack(
        side="left", padx=px(6)
    )


class ClassicCleanup:
    """The FFmpeg box: four steps that stack - noise profile, centre channel, EQ and
    a gate - each on or off, with its own settings - and, if asked, only between
    two times (the theme tunes left alone)."""

    def __init__(self, container: tk.Misc) -> None:
        self.box = tk.LabelFrame(
            container,
            text=t("laugh_track.ffmpeg_tools_enable_one_or_more_they_stack"),
            padx=px(15),
            pady=px(10),
            font=(UI_FONT, 9, "bold"),
            fg=CLR.get("fgdim", "#888888"),
        )
        self._build_profile()
        self._build_centre()
        self._build_eq()
        self._build_gate()
        self._build_span()

    def _build_span(self) -> None:
        """Clean only between two times: the opening and closing music is left alone."""
        row = tk.Frame(self.box)
        row.pack(fill="x", pady=px(8, 0))
        self.span_on = tk.BooleanVar(value=False)
        tk.Checkbutton(
            row,
            text=t("laugh_track.only_between"),
            variable=self.span_on,
            font=(UI_FONT, 10, "bold"),
        ).pack(side="left")
        self.span = RangePicker(row, start="0", end="")
        self.span.pack(side="left", padx=px(6, 0))
        tk.Label(
            row,
            text=t("laugh_track.span_hint"),
            fg=CLR.get("fgdim", "#888888"),
            font=(UI_FONT, 8),
        ).pack(side="left", padx=px(4, 0))

    def _build_profile(self) -> None:
        self.profile = _Step(self.box, t("laugh_track.spectral_section"), True, self.show_steps)
        first = self.profile.line()
        _label(first, "laugh_track.laugh_sample_start_label")
        self.sample_start = tk.StringVar(value="")
        tk.Entry(first, textvariable=self.sample_start, width=10).pack(side="left", padx=px(6))
        tk.Label(first, text=t("laugh_track.laugh_sample_end_label")).pack(
            side="left", padx=px(8, 0)
        )
        self.sample_end = tk.StringVar(value="")
        tk.Entry(first, textvariable=self.sample_end, width=10).pack(side="left", padx=px(6))
        tk.Label(
            first,
            text=t("laugh_track.sample_hint"),
            fg=CLR.get("fgdim", "#888888"),
            font=(UI_FONT, 8),
        ).pack(side="left", padx=px(4, 0))
        second = self.profile.line(4)
        _label(second, "laugh_track.reduction_strength_label")
        self.reduction = tk.DoubleVar(value=20.0)
        _slider(second, self.reduction, 6, 50, 1)
        third = self.profile.line()
        _label(third, "laugh_track.noise_floor")
        self.noise_floor = tk.DoubleVar(value=-30.0)
        _slider(third, self.noise_floor, -60, -10, 1)

    def _build_centre(self) -> None:
        self.centre = _Step(
            self.box, t("laugh_track.center_channel_section"), False, self.show_steps
        )
        row = self.centre.line()
        _label(row, "laugh_track.center_strength_label")
        self.centre_mix = tk.DoubleVar(value=0.8)
        _slider(row, self.centre_mix, 0.5, 1.0, 0.05)
        self.centre_only = tk.BooleanVar(value=False)
        tk.Checkbutton(
            self.centre.settings,
            text=t("laugh_track.aggressive_checkbox"),
            variable=self.centre_only,
        ).pack(anchor="w", padx=px(120))

    def _build_eq(self) -> None:
        self.eq = _Step(self.box, t("laugh_track.frequency_section"), False, self.show_steps)
        first = self.eq.line()
        _label(first, "laugh_track.low_cut_label")
        self.eq_low = tk.StringVar(value="300")
        tk.Entry(first, textvariable=self.eq_low, width=6).pack(side="left", padx=px(4))
        tk.Label(first, text=t("laugh_track.high_cut_label")).pack(side="left", padx=px(12, 0))
        self.eq_high = tk.StringVar(value="5000")
        tk.Entry(first, textvariable=self.eq_high, width=6).pack(side="left", padx=px(4))
        second = self.eq.line()
        _label(second, "laugh_track.cut_depth_label")
        self.eq_depth = tk.DoubleVar(value=8.0)
        _slider(second, self.eq_depth, 2, 24, 1)

    def _build_gate(self) -> None:
        self.gate = _Step(self.box, t("laugh_track.smart_gate_section"), False, self.show_steps)
        first = self.gate.line()
        _label(first, "laugh_track.gate_threshold_label")
        self.gate_threshold = tk.DoubleVar(value=-18.0)
        _slider(first, self.gate_threshold, -40, -6, 1)
        second = self.gate.line()
        _label(second, "laugh_track.compression_ratio_label")
        self.gate_ratio = tk.DoubleVar(value=4.0)
        _slider(second, self.gate_ratio, 2, 20, 0.5)

    def show_steps(self) -> None:
        """Each ticked step shows its settings, right under its own heading."""
        for step in (self.profile, self.centre, self.eq, self.gate):
            if step.use.get():
                step.settings.pack(fill="x", padx=px(20), pady=px(2), after=step.header)
            else:
                step.settings.pack_forget()

    def cleanup(
        self, channels: int, rate: int = 48000, duration: float | None = None
    ) -> lt.Cleanup:
        """The settings for a source with *channels*, *rate* and *duration* (ValueError:
        a number that isn't one, or a range back to front)."""
        from tabs import common

        sample: tuple[float, float] | None = None
        start, end = self.sample_start.get().strip(), self.sample_end.get().strip()
        if self.profile.use.get() and (start or end):
            first = common.number(start, t("laugh_track.laugh_sample_start_label"), 0)
            last = common.number(end, t("laugh_track.laugh_sample_end_label"), 0)
            if last <= first:
                raise ValueError(t("laugh_track.sample_order"))
            sample = (first, last)
        band = lt.LAUGH_BAND
        if self.eq.use.get():
            low = common.number(self.eq_low.get(), t("laugh_track.low_cut_label"), 20, 20000)
            high = common.number(self.eq_high.get(), t("laugh_track.high_cut_label"), 20, 20000)
            if high <= low:
                raise ValueError(t("laugh_track.eq_order"))
            band = (low, high)
        return lt.Cleanup(
            profile=self.profile.use.get(),
            reduction=self.reduction.get(),
            noise_floor=self.noise_floor.get(),
            sample=sample,
            centre=self.centre.use.get(),
            centre_mix=float(self.centre_mix.get()),
            centre_only=self.centre_only.get(),
            channels=channels,
            eq=self.eq.use.get(),
            eq_band=band,
            eq_depth=self.eq_depth.get(),
            gate=self.gate.use.get(),
            gate_threshold=self.gate_threshold.get(),
            gate_ratio=self.gate_ratio.get(),
            between=self.span.span(duration or None) if self.span_on.get() else None,
            rate=rate,
        )
