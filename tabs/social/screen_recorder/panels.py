"""Screen Recorder: the Advanced tab's boxes - what to record, the picture, the
sound, where the file goes and when it stops by itself.  Each builds its box,
owns its settings and hands the page plain values."""

from __future__ import annotations

import os
import sys
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk
from typing import NamedTuple

from core import recorder, tasks
from core.encoders import VideoEncode
from core.i18n import t, t_or
from core.recorder import Region
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, form_row
from tabs.kit.tktyped import on_write, set_enabled
from tabs.kit.widgets import ChoiceBox
from tabs.social.screen_recorder.shared import (
    CODEC_LABELS,
    LOADING_DEVICES,
    NO_AUDIO,
    RECORD_CODECS,
    AreaSelector,
    Chroma,
    RecordCodec,
    WindowPicker,
)
from tabs.widgets import FolderRow

#: a line in the page's log
Say = Callable[[str], object]


def section(parent: tk.Misc, key: str, bottom: int = 6) -> tk.LabelFrame:
    """One of the Advanced tab's boxes, titled with *key*'s text."""
    box = tk.LabelFrame(
        parent,
        text=f" {t(key)} ",
        bg=CLR["bg"],
        fg=CLR["fgdim"],
        font=(UI_FONT, 9),
        padx=px(10),
        pady=px(8),
    )
    box.pack(fill="x", pady=px(0, bottom))
    return box


def _pick_button(parent: tk.Misc, text: str, command: Callable[[], object]) -> None:
    tk.Button(
        parent,
        text=text,
        font=(UI_FONT, 9, "bold"),
        bg=CLR["panel"],
        fg=CLR["accent"],
        cursor="hand2",
        command=command,
    ).pack(side="left")


class Target(NamedTuple):
    """What the Advanced tab records: an area (or a picked window's bounds), or
    a window by its title."""

    region: Region | None
    window: str


class SourcePanel:
    """Full screen (or an area of it) or one window."""

    def __init__(self, tab: tk.Misc, page: tk.Misc, say: Say) -> None:
        self._page = page  # the dialogs' and pickers' owner
        self._say = say
        self.mode = tk.StringVar(value="desktop")  # "desktop" | "window"
        self.window_title = tk.StringVar(value="")  # empty = full screen / region
        self.region: Region | None = None  # (x, y, w, h) - screen area
        self.window_rect: Region | None = None  # picked window bounds
        self.frame = section(tab, "screen_recorder.capture_source_section", bottom=8)
        self.wayland_note: tk.Label | None = None
        row = tk.Frame(self.frame, bg=CLR["bg"])
        row.pack(fill="x")
        for value, key, pad in (
            ("desktop", "screen_recorder.full_screen_region", 0),
            ("window", "screen_recorder.specific_window", 20),
        ):
            tk.Radiobutton(
                row,
                text=t(key),
                variable=self.mode,
                value=value,
                bg=CLR["bg"],
                fg=CLR["fg"],
                selectcolor=CLR["panel"],
                command=self.follow_mode,
            ).pack(side="left", padx=px(pad, 0) if pad else 0)
        self._build_region_row()
        self._build_window_row()
        self.follow_mode()

    def _build_region_row(self) -> None:
        """Desktop mode: the region to record."""
        self.region_row = tk.Frame(self.frame, bg=CLR["bg"])
        self.region_row.pack(fill="x", pady=px(6, 0))
        _pick_button(self.region_row, t("screen_recorder.select_area"), self.pick_area)
        self.lbl_region = tk.Label(
            self.region_row,
            text=t("screen_recorder.current_full_screen"),
            font=(MONO_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        )
        self.lbl_region.pack(side="left", padx=px(8))
        tk.Button(
            self.region_row,
            text=t("snapshot.reset"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            relief="flat",
            cursor="hand2",
            command=self.reset_area,
        ).pack(side="left")

    def _build_window_row(self) -> None:
        """Window mode: the window to record."""
        self.window_row = tk.Frame(self.frame, bg=CLR["bg"])
        self.window_row.pack(fill="x", pady=px(6, 0))
        _pick_button(self.window_row, t("screen_recorder.click_a_window"), self.pick_window)
        tk.Label(
            self.window_row,
            text=t("screen_recorder.or_type_title"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            font=(UI_FONT, 9),
        ).pack(side="left")
        tk.Entry(
            self.window_row,
            textvariable=self.window_title,
            width=30,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))
        self.lbl_window = tk.Label(
            self.window_row, text="", font=(MONO_FONT, 8), bg=CLR["bg"], fg=CLR["green"]
        )
        self.lbl_window.pack(side="left", padx=px(4))

    def follow_mode(self) -> None:
        if self.mode.get() == "desktop":
            self.region_row.pack(fill="x", pady=px(6, 0))
            self.window_row.pack_forget()
        else:
            self.region_row.pack_forget()
            self.window_row.pack(fill="x", pady=px(6, 0))

    def pick_area(self) -> None:
        AreaSelector(self._page, self._set_region)

    def _set_region(self, x: int, y: int, w: int, h: int) -> None:
        self.region = (x, y, w, h)
        self.lbl_region.config(
            text=t("screen_recorder.w_h_at_x_y", w=w, h=h, x=x, y=y), fg=CLR["green"]
        )
        self._say(t("screen_recorder.target_region_w_h_at_offset_x", w=w, h=h, x=x, y=y))

    def reset_area(self) -> None:
        self.region = None
        self.lbl_region.config(text=t("screen_recorder.current_full_screen"), fg=CLR["fgdim"])

    def pick_window(self) -> None:
        if sys.platform != "win32":
            messagebox.showinfo(t("msg.os_limitation_title"), t("msg.window_capture_windows_only"))
            return
        WindowPicker(self._page, self._set_window)

    def _set_window(self, title: str, rect: Region | None = None) -> None:
        self.window_title.set(title)
        self.window_rect = rect
        self.lbl_window.config(text=f"✔ {title[:40]}")
        self._say(t("screen_recorder.window_selected_title", title=title))

    def target(self) -> Target:
        """What to record.  ValueError (said to the person) for window mode with
        no window picked or named."""
        if self.mode.get() == "window":
            window = self.window_title.get().strip()
            if self.window_rect:
                return Target(self.window_rect, window)
            if not window:
                raise ValueError(t("screen_recorder.pick_a_window_or_type_its_title"))
            return Target(None, window)
        return Target(self.region, "")


class VideoPanel:
    """The codec, frame rate, quality, colour detail and encoder speed."""

    def __init__(self, tab: tk.Misc) -> None:
        self.fps = tk.StringVar(value="60")
        self.preset = tk.StringVar(value="superfast")
        self.crf = tk.IntVar(value=18)
        tk.Frame(tab, bg=CLR["border"], height=px(1)).pack(fill="x", pady=px(6))
        box = section(tab, "screen_recorder.video_section")
        self.vcodec = ChoiceBox(
            box, {c: CODEC_LABELS[c] for c in RECORD_CODECS}, RecordCodec.AUTO, width=32
        )
        form_row(
            box,
            0,
            t("common.codec"),
            self.vcodec,
            self._side_label(box, t("screen_recorder.framerate")),
            ttk.Combobox(box, textvariable=self.fps, width=8, values=["24", "30", "60", "120"]),
            label_width=12,
            pady=4,
        )
        self._build_quality(box)
        self._build_colour(box)

    @staticmethod
    def _side_label(box: tk.Misc, text: str) -> tk.Label:
        return tk.Label(box, text=text, bg=CLR["bg"], fg=CLR["fg"], width=10, anchor="e")

    def _build_quality(self, box: tk.LabelFrame) -> None:
        """Quality: the CRF slider and its value."""
        self.crf_row = tk.Frame(box, bg=CLR["bg"])
        form_row(box, 1, t("codec.lbl_crf_quality"), self.crf_row, label_width=12, pady=4)
        tk.Scale(
            self.crf_row,
            variable=self.crf,
            from_=0,
            to=51,
            orient="horizontal",
            length=px(150),
            bg=CLR["bg"],
            fg=CLR["fg"],
            highlightthickness=0,
        ).pack(side="left")
        tk.Label(
            self.crf_row,
            text=t("screen_recorder.lower_better_18_lossless"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(side="left", padx=px(5))

    def _build_colour(self, box: tk.LabelFrame) -> None:
        """Chroma (pixel format) and the encoder preset."""
        self.chroma = ChoiceBox(
            box,
            {
                Chroma.STANDARD: t_or("screen_recorder.chroma_standard", "yuv420p (Standard)"),
                Chroma.FULL: t_or(
                    "screen_recorder.chroma_full", "yuv444p (Full Color, large file)"
                ),
            },
            Chroma.STANDARD,
            width=32,
        )
        self.preset_cb = ttk.Combobox(
            box,
            textvariable=self.preset,
            width=12,
            state="readonly",
            values=["ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow"],
        )
        form_row(
            box,
            2,
            t("codec.lbl_pixel_format"),
            self.chroma,
            self._side_label(box, t("screen_recorder.encoder_preset")),
            self.preset_cb,
            label_width=12,
            pady=4,
        )

    def encode(self, ext: str) -> VideoEncode:
        """The codec, quality and speed as an encoder setting for an *ext* file."""
        from core import encoders as enc

        _label, codec, hw = RECORD_CODECS[self.vcodec.value]
        ve = enc.video(
            codec,
            recorder.quality_for_crf(int(self.crf.get())),
            speed=recorder.speed_for_preset(self.preset.get()),
            hw=hw,
            container=ext.lstrip("."),
        )
        if self.chroma.value is Chroma.FULL:
            enc.full_chroma(ve)
        return ve


class AudioPanel:
    """Two sound sources (found in the background), the sound codec, the mouse
    pointer and the container."""

    def __init__(self, tab: tk.Misc) -> None:
        self.src1 = tk.StringVar(value=NO_AUDIO)
        self.src2 = tk.StringVar(value=NO_AUDIO)
        self.acodec = tk.StringVar(value="aac")
        self.container = tk.StringVar(value=".mp4")
        self.cursor = tk.BooleanVar(value=True)
        self._ids: dict[str, str] = {}  # what a source is called -> its device
        box = section(tab, "screen_recorder.audio_sources_section")
        self.cb1 = ttk.Combobox(box, textvariable=self.src1, width=28, state="readonly")
        self.cb2 = ttk.Combobox(box, textvariable=self.src2, width=28, state="readonly")
        form_row(
            box,
            0,
            t("screen_recorder.source_1"),
            self.cb1,
            tk.Label(box, text=t("screen_recorder.source_2"), bg=CLR["bg"], fg=CLR["fg"]),
            self.cb2,
            pady=4,
        )
        self.acodec_cb = ttk.Combobox(
            box,
            textvariable=self.acodec,
            width=10,
            state="readonly",
            values=["aac", "flac", "libopus", "pcm_s16le"],
        )
        form_row(
            box,
            1,
            t("codec.lbl_audio"),
            self.acodec_cb,
            tk.Checkbutton(
                box,
                text=t("screen_recorder.capture_mouse_cursor"),
                variable=self.cursor,
                bg=CLR["bg"],
                fg=CLR["fg"],
                selectcolor=CLR["panel"],
            ),
            pady=8,
        )
        form_row(
            box,
            2,
            t("screen_recorder.container"),
            ttk.Combobox(
                box,
                textvariable=self.container,
                width=10,
                state="readonly",
                values=[".mp4", ".mkv", ".mov"],
            ),
        )
        self.cb1.set(LOADING_DEVICES)
        tasks.submit(self._find_devices)

    def _find_devices(self) -> None:
        """Worker thread: the sound sources (the computer's own sound too)."""
        sources = recorder.audio_sources()
        self.cb1.after(0, lambda: self.show_devices(sources))

    def show_devices(self, sources: list[tuple[str, str]]) -> None:
        self._ids = {label: sid for sid, label in sources}
        labels = [NO_AUDIO] + [label for _sid, label in sources]
        try:
            self.cb1.config(values=labels)
            self.cb2.config(values=labels)
            system = recorder.system_sound_source(sources)
            self.src1.set(next((label for sid, label in sources if sid == system), NO_AUDIO))
            self.src2.set(NO_AUDIO)
        except tk.TclError:
            pass

    def _device(self, var: tk.StringVar) -> str:
        label = var.get()
        if not label or label in (NO_AUDIO, LOADING_DEVICES):
            return ""
        return self._ids.get(label, label)

    def sources(self, *, both: bool = True) -> list[str]:
        """The chosen sources' devices (just the first, for Simple mode)."""
        chosen = (self.src1, self.src2) if both else (self.src1,)
        return [d for d in (self._device(v) for v in chosen) if d]


class OutputPanel:
    """The folder recordings go to and their names ({date}, {time}, {counter})."""

    def __init__(self, tab: tk.Misc, fallback: Callable[[], str]) -> None:
        self.folder = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "Desktop"))
        self.template = tk.StringVar(value="StudioCapture_{date}_{time}")
        box = section(tab, "screen_recorder.output_path_section")
        FolderRow(
            box, t("screen_recorder.folder"), self.folder, open_button=True, fallback=fallback
        ).pack(fill="x")
        r1 = tk.Frame(box, bg=CLR["bg"])
        r1.pack(fill="x", pady=px(6, 0))
        tk.Label(
            r1, text=t("screen_recorder.filename"), bg=CLR["bg"], fg=CLR["fg"], width=10, anchor="e"
        ).pack(side="left")
        tk.Entry(
            r1,
            textvariable=self.template,
            width=38,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))
        tk.Label(
            r1,
            text=t("screen_recorder.tokens_date_time_counter"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(side="left", padx=px(4))

    def path(self, ext: str) -> str:
        """A new recording's file (its folder made)."""
        folder = self.folder.get().strip() or recorder.default_folder()
        os.makedirs(folder, exist_ok=True)
        return recorder.recording_name(folder, self.template.get(), ext)


class AutoStopPanel:
    """Stop by itself after a set time."""

    def __init__(self, tab: tk.Misc) -> None:
        self.on = tk.BooleanVar(value=False)
        self.hh = tk.StringVar(value="00")
        self.mm = tk.StringVar(value="05")
        self.ss = tk.StringVar(value="00")
        box = section(tab, "screen_recorder.auto_stop_section", bottom=8)
        tick = tk.Checkbutton(
            box,
            text=t("screen_recorder.auto_stop_recording_after"),
            variable=self.on,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["panel"],
        )
        tick.pack(side="left")
        for var, label in ((self.hh, "HH:"), (self.mm, "MM:"), (self.ss, "SS")):
            tk.Label(box, text=label, bg=CLR["bg"], fg=CLR["fgdim"], font=(UI_FONT, 9)).pack(
                side="left", padx=px(8, 2)
            )
            tk.Entry(
                box,
                textvariable=var,
                width=3,
                bg=CLR["panel"],
                fg=CLR["fg"],
                insertbackground=CLR["fg"],
                justify="center",
            ).pack(side="left")
        tk.Label(
            box,
            text=t("screen_recorder.00_05_00_5_minutes"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(side="left", padx=px(6))
        # the time applies only with "Auto-stop" ticked
        self.fields = [w for w in box.winfo_children() if w is not tick]
        on_write(self.on, lambda: set_enabled(self.on.get(), *self.fields))
        set_enabled(self.on.get(), *self.fields)

    def seconds(self) -> int | None:
        """The time to stop after (None: until stopped).  ValueError when it isn't
        whole numbers."""
        if not self.on.get():
            return None
        return recorder.auto_stop(self.hh.get(), self.mm.get(), self.ss.get())
