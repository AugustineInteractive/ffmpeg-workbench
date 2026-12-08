"""
tabs/kit/webcam_panels.py - Webcam Studio's other settings (tabs/social/
webcam/): where the chosen layer's pictures come from, the title, logo and
teleprompter, the sound and voice changer, and photos.

Each panel keeps plain values the page turns into a scene once the Vision
pack is ready; *on_change* fires whenever something changes.
"""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import Any

from core import ass
from core.i18n import Labels, t, t_or
from core.ops import voice
from core.scaling import px
from core.webcam import devices, names
from core.webcam.stack import SourceChoice
from tabs.base_tab import CLR
from tabs.kit import dialogs
from tabs.kit.tktyped import on_write, raise_above
from tabs.kit.widgets import ColourButton

KINDS = Labels(
    "webcam.kind", {"camera": "Camera", "video": "Video(s)", "picture": "Picture", "off": "Nothing"}
)
CANVASES = Labels(
    "webcam.canvas",
    {
        "1280x720": "1280 x 720 (HD, landscape)",
        "1920x1080": "1920 x 1080 (Full HD, landscape)",
        "2560x1440": "2560 x 1440 (1440p, landscape)",
        "3840x2160": "3840 x 2160 (4K, landscape)",
        "1080x1920": "1080 x 1920 (vertical: Shorts, TikTok, Reels)",
        "1080x1080": "1080 x 1080 (square)",
        "720x1280": "720 x 1280 (vertical, lighter)",
    },
)
LAYOUTS = Labels("webcam.layout", names.LAYOUT_NAMES)
PLACES = Labels(
    "webcam.place",
    {
        "lower_left": "Lower left",
        "lower_middle": "Lower middle",
        "top_left": "Top left",
        "top_middle": "Top middle",
        "top_right": "Top right",
        "bottom_right": "Bottom right",
    },
)
VOICES = Labels(
    "webcam.voice",
    {"none": "My own voice", **{k: v.label for k, v in voice.PRESETS.items() if k != "custom"}},
)
FORMATS = Labels("webcam.photo_format", {"jpg": "JPEG", "png": "PNG (lossless)", "webp": "WebP"})
CAMERA_SIZES = ("640x480", "1280x720", "1920x1080", "2560x1440", "3840x2160")
FPS = ("15", "24", "30", "60")


def _row(box: tk.Misc, row: int, label: str, *widgets: tk.Widget) -> None:
    tk.Label(box, text=label, anchor="w").grid(row=row, column=0, sticky="w", pady=px(2))
    holder = tk.Frame(box)
    holder.grid(row=row, column=1, sticky="w")
    for w in widgets:
        w.pack(in_=holder, side="left", padx=px(0, 4))
        raise_above(w, holder)  # made before the holder: would be drawn behind it


_PLACES: dict[str, dict[str, Any]] = {}  # where each widget taken off view was gridded


def _on_view(widgets: list[tk.Widget], shown: bool) -> None:
    """Put gridded *widgets* back in their places, or take them off view (forgotten,
    so nothing counts them as laid out: the page's layout checks rely on that)."""
    for w in widgets:
        key = str(w)
        if shown:
            if key in _PLACES and not w.winfo_manager():
                w.grid(**_PLACES[key])
        elif w.winfo_manager() == "grid":
            _PLACES[key] = {k: v for k, v in w.grid_info().items() if k != "in"}
            w.grid_forget()


def _combo(
    box: tk.Misc, var: tk.StringVar, values: list[str], width: int, on_pick: Callable[[], object]
) -> ttk.Combobox:
    combo = ttk.Combobox(box, textvariable=var, values=values, state="readonly", width=width)
    combo.bind("<<ComboboxSelected>>", lambda _e: on_pick())
    return combo


def canvas_tab(
    notebook: ttk.Notebook,
    variables: tuple[tk.StringVar, tk.StringVar],
    on_change: Callable[[], object],
) -> tk.Frame:
    """The "Size & frame rate" tab: the whole video's size and frames a second
    (*variables*, as CANVASES labels and a number)."""
    page = tk.Frame(notebook, padx=px(8), pady=px(6))
    notebook.add(page, text=t("webcam.tab_canvas"))
    size, fps = variables
    _row(
        page,
        0,
        t_or("webcam.canvas_label", "Video size:"),
        _combo(page, size, list(CANVASES.values()), 38, on_change),
    )
    _row(
        page,
        1,
        t_or("webcam.fps", "Frames a second:"),
        _combo(page, fps, ["24", "25", "30", "60"], 5, on_change),
    )
    tk.Label(page, text=t("webcam.canvas_hint"), fg=CLR["fgdim"], anchor="w").grid(
        row=2, column=0, columnspan=2, sticky="w", pady=px(6, 0)
    )
    return page


class SourcePanel(tk.Frame):
    """What the chosen layer shows (the Source tab): a camera (which, how big,
    how fast), videos (one after another, looping or not), a picture, or
    nothing.  Only the settings of what it shows are on view.  *on_change*
    gets the new :class:`~core.webcam.stack.SourceChoice` after every change
    a person makes (never while :meth:`show` fills it in)."""

    def __init__(self, parent: tk.Misc, on_change: Callable[[SourceChoice], object]) -> None:
        super().__init__(parent, padx=px(8), pady=px(6))
        self._on_change = on_change
        self._loading = True
        self.kind = tk.StringVar(value=KINDS["camera"])
        self.camera = tk.StringVar()
        self.size = tk.StringVar(value="1280x720")
        self.fps = tk.StringVar(value="30")
        self.loop = tk.BooleanVar(value=True)
        self.paths: list[str] = []
        self.cameras: list[Any] = []
        _row(
            self,
            0,
            t_or("webcam.shows", "Shows:"),
            _combo(self, self.kind, list(KINDS.values()), 12, lambda: None),
        )
        self.camera_box = _combo(self, self.camera, [], 34, lambda: None)
        self.camera_line = (
            _combo(self, self.size, list(CAMERA_SIZES), 10, lambda: None),
            _combo(self, self.fps, list(FPS), 4, lambda: None),
        )
        _row(self, 1, t_or("webcam.camera", "Camera:"), self.camera_box)
        _row(self, 2, t_or("webcam.camera_size", "Size / frames a second:"), *self.camera_line)
        # shown only when a USB 2 port is why the camera can't send the size chosen
        self.usb_hint = tk.Label(
            self, text="", anchor="w", fg=CLR["orange"], wraplength=px(420), justify="left"
        )
        self._build_files()
        self._by_row = {row: list(self.grid_slaves(row=row)) for row in (1, 2, 4, 5)}
        self.empty_hint = tk.Label(
            self, text=t("webcam.empty_hint"), anchor="w", fg=CLR["fgdim"], justify="left",
            wraplength=px(420),
        )  # fmt: skip
        for var in (self.kind, self.camera, self.size, self.fps, self.loop):
            on_write(var, self._written)
        self._loading = False
        self._arrange()

    def _build_files(self) -> None:
        self.files = tk.Label(
            self, text="", anchor="w", fg=CLR["fgdim"], wraplength=px(420), justify="left"
        )
        buttons = tk.Frame(self)
        tk.Button(
            buttons,
            text=t_or("webcam.choose_files", "Choose…"),
            relief="flat",
            command=self._choose,
        ).pack(side="left")
        self.loop_box = tk.Checkbutton(
            buttons, text=t_or("webcam.loop", "Loop"), variable=self.loop
        )
        self.loop_box.pack(side="left", padx=px(6))
        _row(self, 4, t_or("webcam.files", "File(s):"), buttons)
        self.files.grid(row=5, column=0, columnspan=2, sticky="w")

    @property
    def code(self) -> str:
        return KINDS.code_of(self.kind.get(), "camera")

    def _rows(self, row: int) -> list[tk.Widget]:
        return self._by_row[row]

    def _arrange(self) -> None:
        """Only what the chosen kind uses is on view."""
        code = self.code
        _on_view([*self._rows(1), *self._rows(2)], code == "camera")
        _on_view([*self._rows(4), *self._rows(5)], code in ("video", "picture"))
        if code == "video":
            self.loop_box.pack(side="left", padx=px(6))
        else:
            self.loop_box.pack_forget()
        if code == "off":
            self.empty_hint.grid(row=6, column=0, columnspan=2, sticky="w", pady=px(4, 0))
        else:
            self.empty_hint.grid_remove()
        self._show_usb_hint()

    def _written(self) -> None:
        if self._loading:
            return
        self._arrange()
        self._on_change(self.value())

    def _show_usb_hint(self) -> None:
        """Say so when the camera is on USB 2 and that's why it can't send the
        size chosen (a 4K camera there only sends its smaller sizes)."""
        camera = self.camera_found()
        w, _x, h = self.size.get().partition("x")
        limit = (
            devices.held_back_by_usb2(camera, int(w or 1280), int(h or 720))
            if self.code == "camera" and camera is not None
            else None
        )
        if limit is None:
            self.usb_hint.grid_remove()
            return
        self.usb_hint.config(
            text=t_or(
                "webcam.usb2_hint",
                "This camera is connected over USB 2, so it sends at most {size} here. "
                "If it can do more (such as 4K), plug it into a USB 3 port (often blue, "
                "or marked SS) with a USB 3 cable.",
            ).format(size=f"{limit[0]} x {limit[1]}")
        )
        self.usb_hint.grid(row=3, column=0, columnspan=2, sticky="w", pady=px(0, 2))

    def camera_found(self) -> Any:
        """The camera chosen (core.webcam.devices.Camera), None for none."""
        return next((c for c in self.cameras if c.label == self.camera.get()), None)

    def set_cameras(self, cameras: list[Any]) -> None:
        """The cameras found (core.webcam.devices.Camera); no change is reported."""
        self.cameras = cameras
        labels = [c.label for c in cameras] or [t_or("webcam.no_camera", "(no camera found)")]
        self.camera_box.configure(values=labels)
        self._loading = True
        try:
            if self.camera.get() not in labels:
                self.camera.set(labels[0])
        finally:
            self._loading = False
        self._show_usb_hint()  # the same name may now be a camera on another port

    def _choose(self) -> None:
        if self.code == "picture":
            path = dialogs.askopenfilename(
                filetypes=[(t_or("webcam.pictures", "Pictures"), "*.png *.jpg *.jpeg *.webp *.bmp")]
            )
            chosen = [path] if path else []
        else:
            chosen = list(dialogs.askopenfilenames())
        if chosen:
            self.set_paths(chosen)

    def set_paths(self, paths: list[str]) -> None:
        self.paths = list(paths)
        self._show_files()
        self._on_change(self.value())

    def _show_files(self) -> None:
        text = "  •  ".join(os.path.basename(p) for p in self.paths)
        self.files.config(text=text or t("webcam.no_file"))

    def show(self, choice: SourceChoice) -> None:
        """Show a layer's source (nothing is reported)."""
        self._loading = True
        try:
            self.kind.set(KINDS[choice.kind])
            if choice.camera or not self.camera.get():
                self.camera.set(choice.camera)
            self.size.set(choice.size)
            self.fps.set(str(choice.fps))
            self.loop.set(choice.loop)
            self.paths = list(choice.paths)
        finally:
            self._loading = False
        self._show_files()
        self._arrange()

    def value(self) -> SourceChoice:
        """What the panel shows."""
        return SourceChoice(
            kind=self.code,
            camera=self.camera.get(),
            size=self.size.get() or "1280x720",
            fps=int(self.fps.get() or 30),
            paths=tuple(self.paths),
            loop=bool(self.loop.get()),
        )


class OverlayPanel(tk.Frame):
    """The title, the logo, the teleprompter and the framing grid."""

    def __init__(self, parent: tk.Misc, on_change: Callable[[], object]) -> None:
        super().__init__(parent, padx=px(8), pady=px(6))
        self._on_change = on_change
        self.title = tk.StringVar()
        self.font = tk.StringVar(value=ass.families()[0])
        self.size = tk.DoubleVar(value=0.06)
        self.colour = "#FFFFFF"
        self.strip = tk.BooleanVar(value=True)
        self.place = tk.StringVar(value=PLACES["lower_left"])
        self.logo = tk.StringVar()
        self.logo_size = tk.DoubleVar(value=0.14)
        self.logo_place = tk.StringVar(value=PLACES["top_right"])
        self.grid_on = tk.BooleanVar(value=False)
        self.prompter_on = tk.BooleanVar(value=False)
        self.prompter_speed = tk.DoubleVar(value=1.0)
        for var in (self.title, self.size, self.strip, self.logo, self.logo_size):
            var.trace_add("write", self._traced)
        self._build()

    def _build(self) -> None:
        tk.Label(
            self, text=t_or("webcam.title", "Title (a name strip or caption):"), anchor="w"
        ).grid(row=0, column=0, columnspan=2, sticky="w")
        tk.Entry(self, textvariable=self.title, width=40).grid(
            row=1, column=0, columnspan=2, sticky="w"
        )
        fonts = _combo(self, self.font, ass.families(), 16, self._on_change)
        colour = ColourButton(self, self.colour, show_hex=False, width=3, on_change=self._colour)
        _row(self, 2, t_or("webcam.font", "Font:"), fonts, colour)
        size = tk.Scale(
            self,
            variable=self.size,
            from_=0.03,
            to=0.15,
            resolution=0.005,
            orient="horizontal",
            length=px(160),
            showvalue=False,
        )
        _row(self, 3, t_or("webcam.text_size", "Size:"), size)
        strip = tk.Checkbutton(
            self, text=t_or("webcam.strip", "Dark strip behind"), variable=self.strip
        )
        _row(
            self,
            4,
            t_or("webcam.where", "Where:"),
            _combo(self, self.place, list(PLACES.values()), 14, self._on_change),
            strip,
        )
        tk.Label(self, text=t_or("webcam.logo", "Logo (a picture):"), anchor="w").grid(
            row=5, column=0, columnspan=2, sticky="w", pady=px(6, 0)
        )
        line = tk.Frame(self)
        line.grid(row=6, column=0, columnspan=2, sticky="w")
        tk.Entry(line, textvariable=self.logo, width=30).pack(side="left")
        tk.Button(line, text="…", relief="flat", command=self._choose_logo).pack(side="left")
        logo_size = tk.Scale(
            self,
            variable=self.logo_size,
            from_=0.05,
            to=0.4,
            resolution=0.01,
            orient="horizontal",
            length=px(160),
            showvalue=False,
        )
        _row(
            self,
            7,
            t_or("webcam.logo_size", "Logo size / where:"),
            logo_size,
            _combo(self, self.logo_place, list(PLACES.values()), 12, self._on_change),
        )
        self._build_preview_only()

    def _build_preview_only(self) -> None:
        tk.Label(
            self,
            text=t_or("webcam.on_preview", "On the preview only (never recorded):"),
            anchor="w",
            font=("TkDefaultFont", 9, "bold"),
        ).grid(row=8, column=0, columnspan=2, sticky="w", pady=px(8, 0))
        tk.Checkbutton(
            self, text=t_or("webcam.grid", "Framing grid (thirds)"), variable=self.grid_on
        ).grid(row=9, column=0, columnspan=2, sticky="w")
        tk.Checkbutton(
            self,
            text=t_or("webcam.prompter", "Teleprompter - your script scrolls over the preview:"),
            variable=self.prompter_on,
        ).grid(row=10, column=0, columnspan=2, sticky="w")
        self.prompter = tk.Text(self, width=42, height=5, wrap="word")
        self.prompter.grid(row=11, column=0, columnspan=2, sticky="w")
        speed = tk.Scale(
            self,
            variable=self.prompter_speed,
            from_=0.2,
            to=4,
            resolution=0.1,
            orient="horizontal",
            length=px(160),
            showvalue=False,
        )
        _row(self, 12, t_or("webcam.prompter_speed", "Scroll speed:"), speed)

    def _traced(self, *_: object) -> None:
        self._on_change()

    def _colour(self, colour: str) -> None:
        self.colour = colour
        self._on_change()

    def _choose_logo(self) -> None:
        path = dialogs.askopenfilename(
            filetypes=[(t_or("webcam.pictures", "Pictures"), "*.png *.jpg *.jpeg *.webp")]
        )
        if path:
            self.logo.set(path)

    def values(self) -> dict[str, Any]:
        return {
            "text": self.title.get(),
            "font": self.font.get() or "sans",
            "size": float(self.size.get()),
            "colour": self.colour,
            "strip": bool(self.strip.get()),
            "place": PLACES.code_of(self.place.get(), "lower_left"),
            "logo": self.logo.get().strip(),
            "logo_size": float(self.logo_size.get()),
            "logo_place": PLACES.code_of(self.logo_place.get(), "top_right"),
        }

    def script(self) -> str:
        return self.prompter.get("1.0", "end").strip()

    def title_and_logo(self) -> tuple[Any, Any]:
        """The title and logo as the scene takes them (core.webcam.overlays)."""
        from core.webcam import overlays

        o = self.values()
        title = overlays.Title(
            o["text"],
            o["font"],
            o["size"],
            o["colour"],
            "#000000" if o["strip"] else "",
            0.55,
            o["place"],
        )
        return title, overlays.Logo(o["logo"], o["logo_size"], 0.9, o["logo_place"])


class SoundPanel(tk.Frame):
    """The microphone, the voice changer and how loud the videos' sound is."""

    def __init__(self, parent: tk.Misc, try_voice: Callable[[], object]) -> None:
        super().__init__(parent, padx=px(8), pady=px(6))
        self.mic = tk.StringVar()
        self.mics: list[tuple[str, str]] = []
        self.voice = tk.StringVar(value=VOICES["none"])
        self.pitch = tk.DoubleVar(value=0.0)
        self.mic_volume = tk.DoubleVar(value=1.0)
        self.video_volume = tk.DoubleVar(value=0.6)
        self.mic_box = _combo(self, self.mic, [], 36, lambda: None)
        _row(self, 0, t_or("webcam.mic", "Microphone:"), self.mic_box)
        _row(
            self,
            1,
            t_or("webcam.voice_label", "Voice:"),
            _combo(self, self.voice, list(VOICES.values()), 26, lambda: None),
        )
        pitch = tk.Scale(
            self,
            variable=self.pitch,
            from_=-12,
            to=12,
            resolution=1,
            orient="horizontal",
            length=px(180),
        )
        _row(self, 2, t_or("webcam.pitch", "Extra pitch (semitones):"), pitch)
        for row, (label, var, hi) in enumerate(
            (
                (t_or("webcam.mic_volume", "Microphone volume:"), self.mic_volume, 3.0),
                (
                    t_or("webcam.video_volume", "Videos' own sound (0 = off):"),
                    self.video_volume,
                    1.5,
                ),
            ),
            start=3,
        ):
            _row(
                self,
                row,
                label,
                tk.Scale(
                    self,
                    variable=var,
                    from_=0,
                    to=hi,
                    resolution=0.05,
                    orient="horizontal",
                    length=px(180),
                ),
            )
        tk.Button(
            self,
            text=t_or("webcam.try_voice", "🎙 Try my voice (records 5 seconds, then plays it back)"),
            relief="flat",
            command=try_voice,
        ).grid(row=5, column=0, columnspan=2, sticky="w", pady=px(6))

    def set_mics(self, mics: list[tuple[str, str]]) -> None:
        self.mics = [("", t_or("webcam.no_mic", "No sound")), *mics]
        labels = [label for _id, label in self.mics]
        self.mic_box.configure(values=labels)
        default = next(
            (label for mid, label in self.mics if mid == "default"), labels[min(1, len(labels) - 1)]
        )
        if self.mic.get() not in labels:
            self.mic.set(default)

    def mic_id(self) -> str:
        return next((mid for mid, label in self.mics if label == self.mic.get()), "")

    def voice_filter(self) -> str:
        code = VOICES.code_of(self.voice.get(), "none")
        semitones = float(self.pitch.get())
        if code == "none":
            return (
                voice.voice_filter("custom", semitones, 48000, True, voice.rubberband_available())
                if abs(semitones) > 0.01
                else ""
            )
        return voice.voice_filter(code, semitones, 48000, True, voice.rubberband_available())


class PhotoPanel(tk.Frame):
    """How photos are taken: format, timer, bursts, a photo-booth strip."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, padx=px(8), pady=px(6))
        self.format = tk.StringVar(value=FORMATS["jpg"])
        self.quality = tk.IntVar(value=95)
        self.timer = tk.StringVar(value="0")
        self.burst = tk.IntVar(value=1)
        self.strip = tk.BooleanVar(value=False)
        self.flash = tk.BooleanVar(value=True)
        _row(
            self,
            0,
            t_or("webcam.photo_format_label", "Format:"),
            _combo(self, self.format, list(FORMATS.values()), 16, lambda: None),
        )
        _row(
            self,
            1,
            t_or("webcam.quality", "Quality:"),
            tk.Scale(
                self, variable=self.quality, from_=60, to=100, orient="horizontal", length=px(160)
            ),
        )
        _row(
            self,
            2,
            t_or("webcam.timer", "Timer (seconds):"),
            _combo(self, self.timer, ["0", "3", "5", "10"], 4, lambda: None),
        )
        _row(
            self,
            3,
            t_or("webcam.burst", "Photos in a row:"),
            tk.Scale(
                self, variable=self.burst, from_=1, to=10, orient="horizontal", length=px(160)
            ),
        )
        tk.Checkbutton(
            self,
            text=t_or("webcam.strip_photo", "Also make a photo-booth strip of them"),
            variable=self.strip,
        ).grid(row=4, column=0, columnspan=2, sticky="w")
        tk.Checkbutton(
            self, text=t_or("webcam.flash", "Flash the preview"), variable=self.flash
        ).grid(row=5, column=0, columnspan=2, sticky="w")

    def ext(self) -> str:
        return "." + FORMATS.code_of(self.format.get(), "jpg")
