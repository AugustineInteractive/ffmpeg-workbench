"""
Webcam Studio's other settings: where the chosen layer's pictures come from
(the Source tab), the whole video's size and speed, the title, logo and
teleprompter, the sound and voice changer, photos, and the recording timer.

Each keeps plain values (under the names 1.4 saved them by) that the page
turns into a scene; *on_change* fires whenever a person changes something.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ass
from core.i18n import Labels, t, t_or
from core.ops import voice
from core.webcam import devices, names
from core.webcam import timer as wt
from core.webcam.stack import SourceChoice
from gui.kit import dialogs
from gui.kit.part import Part
from gui.kit.var import BooleanVar, DoubleVar, IntVar, StringVar
from gui.kit.widgets import ColourBox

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
CANVAS_FPS = ("24", "25", "30", "60")


class SourcePanel(Part):
    """What the chosen layer shows (the Source tab): a camera (which, how big,
    how fast), videos (one after another, looping or not), a picture, or
    nothing.  *on_change* gets the new SourceChoice after every change a
    person makes (never while :meth:`show` fills it in)."""

    changed = Signal()

    def __init__(self, on_change: Callable[[SourceChoice], object]) -> None:
        super().__init__()
        self._on_change = on_change
        self._loading = True
        self.kind = StringVar(KINDS["camera"])
        self.camera = StringVar()
        self.size = StringVar("1280x720")
        self.fps = StringVar("30")
        self.loop = BooleanVar(True)
        self.paths: list[str] = []
        self.cameras: list[Any] = []
        self._camera_labels: list[str] = []
        self._usb_hint = ""
        for var in (self.kind, self.camera, self.size, self.fps, self.loop):
            var.trace_add("write", lambda *_: self._written())
        self._loading = False

    # what the QML shows ────────────────────────────────────────────────────
    def _g_code(self) -> str:
        return self.code

    def _g_cameras(self) -> list[str]:
        return list(self._camera_labels) or [t_or("webcam.no_camera", "(no camera found)")]

    def _g_files(self) -> str:
        return "  •  ".join(os.path.basename(p) for p in self.paths) or t("webcam.no_file")

    def _g_usb(self) -> str:
        return self._usb_hint

    def _g_kinds(self) -> list[str]:
        return list(KINDS.values())

    def _g_sizes(self) -> list[str]:
        return list(CAMERA_SIZES)

    def _g_fps(self) -> list[str]:
        return list(FPS)

    kindCode = Property(str, _g_code, notify=changed)  # type: ignore[assignment]
    cameraChoices = Property("QVariantList", _g_cameras, notify=changed)  # type: ignore[assignment]
    filesText = Property(str, _g_files, notify=changed)  # type: ignore[assignment]
    usbHint = Property(str, _g_usb, notify=changed)  # type: ignore[assignment]
    kindChoices = Property("QVariantList", _g_kinds, constant=True)  # type: ignore[assignment]
    sizeChoices = Property("QVariantList", _g_sizes, constant=True)  # type: ignore[assignment]
    fpsChoices = Property("QVariantList", _g_fps, constant=True)  # type: ignore[assignment]

    @property
    def code(self) -> str:
        return KINDS.code_of(self.kind.get(), "camera")

    def _written(self) -> None:
        if self._loading:
            return
        self._show_usb_hint()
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
        self._usb_hint = (
            ""
            if limit is None
            else t_or(
                "webcam.usb2_hint",
                "This camera is connected over USB 2, so it sends at most {size} here. "
                "If it can do more (such as 4K), plug it into a USB 3 port (often blue, "
                "or marked SS) with a USB 3 cable.",
            ).format(size=f"{limit[0]} x {limit[1]}")
        )
        self.changed.emit()

    def camera_found(self) -> Any:
        """The camera chosen (core.webcam.devices.Camera), None for none."""
        return next((c for c in self.cameras if c.label == self.camera.get()), None)

    def set_cameras(self, cameras: list[Any]) -> None:
        """The cameras found (core.webcam.devices.Camera); no change is reported."""
        self.cameras = cameras
        self._camera_labels = [c.label for c in cameras]
        labels = self._g_cameras()
        self._loading = True
        try:
            if self.camera.get() not in labels:
                self.camera.set(labels[0])
        finally:
            self._loading = False
        self._show_usb_hint()  # the same name may now be a camera on another port

    @Slot()
    def choose(self) -> None:
        if self.code == "picture":
            path = dialogs.ask_open("image", title=t_or("webcam.pictures", "Pictures"))
            chosen = [path] if path else []
        else:
            chosen = list(dialogs.ask_open_many("video"))
        if chosen:
            self.set_paths(chosen)

    def set_paths(self, paths: list[str]) -> None:
        self.paths = list(paths)
        self.changed.emit()
        self._on_change(self.value())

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
        self._show_usb_hint()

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


class OverlayPanel(Part):
    """The title, the logo, the teleprompter and the framing grid."""

    def __init__(self, on_change: Callable[[], object]) -> None:
        super().__init__()
        self._on_change = on_change
        self.title = StringVar()
        self.font = StringVar(ass.families()[0])
        self.size = DoubleVar(0.06)
        self.strip = BooleanVar(True)
        self.place = StringVar(PLACES["lower_left"])
        self.logo = StringVar()
        self.logo_size = DoubleVar(0.14)
        self.logo_place = StringVar(PLACES["top_right"])
        self.grid_on = BooleanVar(False)
        self.prompter_on = BooleanVar(False)
        self.prompter_speed = DoubleVar(1.0)
        self.prompter_text = StringVar()
        self.colour_box = ColourBox("#FFFFFF", on_change=lambda _c: self._on_change())
        for var in (
            self.title, self.font, self.size, self.strip, self.place,
            self.logo, self.logo_size, self.logo_place,
        ):  # fmt: skip
            var.trace_add("write", lambda *_: self._on_change())

    @property
    def colour(self) -> str:
        return self.colour_box.colour

    def _g_fonts(self) -> list[str]:
        return ass.families()

    def _g_places(self) -> list[str]:
        return list(PLACES.values())

    def _g_colour(self) -> QObject:
        return self.colour_box

    fontChoices = Property("QVariantList", _g_fonts, constant=True)  # type: ignore[assignment]
    placeChoices = Property("QVariantList", _g_places, constant=True)  # type: ignore[assignment]
    colourBox = Property(QObject, _g_colour, constant=True)  # type: ignore[assignment]

    @Slot()
    def choose_logo(self) -> None:
        path = dialogs.ask_open("image", title=t_or("webcam.logo", "Logo (a picture):"))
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
        return self.prompter_text.get().strip()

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


class SoundPanel(Part):
    """The microphone, the voice changer and how loud the videos' sound is."""

    changed = Signal()

    def __init__(self, try_voice: Callable[[], object]) -> None:
        super().__init__()
        self._try_voice = try_voice
        self.mic = StringVar()
        self.mics: list[tuple[str, str]] = []
        self.voice = StringVar(VOICES["none"])
        self.pitch = DoubleVar(0.0)
        self.mic_volume = DoubleVar(1.0)
        self.video_volume = DoubleVar(0.6)

    def _g_mics(self) -> list[str]:
        return [label for _id, label in self.mics]

    def _g_voices(self) -> list[str]:
        return list(VOICES.values())

    micChoices = Property("QVariantList", _g_mics, notify=changed)  # type: ignore[assignment]
    voiceChoices = Property("QVariantList", _g_voices, constant=True)  # type: ignore[assignment]

    @Slot()
    def try_voice(self) -> None:
        self._try_voice()

    def set_mics(self, mics: list[tuple[str, str]]) -> None:
        self.mics = [("", t_or("webcam.no_mic", "No sound")), *mics]
        labels = self._g_mics()
        self.changed.emit()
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


class PhotoPanel(Part):
    """How photos are taken: format, timer, bursts, a photo-booth strip."""

    def __init__(self) -> None:
        super().__init__()
        self.format = StringVar(FORMATS["jpg"])
        self.quality = IntVar(95)
        self.timer = StringVar("0")
        self.burst = IntVar(1)
        self.strip = BooleanVar(False)
        self.flash = BooleanVar(True)

    def _g_formats(self) -> list[str]:
        return list(FORMATS.values())

    def _g_timers(self) -> list[str]:
        return ["0", "3", "5", "10"]

    formatChoices = Property("QVariantList", _g_formats, constant=True)  # type: ignore[assignment]
    timerChoices = Property("QVariantList", _g_timers, constant=True)  # type: ignore[assignment]

    def ext(self) -> str:
        return "." + FORMATS.code_of(self.format.get(), "jpg")


class RecordTimer(Part):
    """The row under Record: count down [3] s, stop after [1:30]."""

    def __init__(self) -> None:
        super().__init__()
        self.countdown_var = StringVar("0")
        self.limit_var = StringVar("")

    def _g_counts(self) -> list[str]:
        return [str(s) for s in wt.COUNTDOWNS]

    countdownChoices = Property("QVariantList", _g_counts, constant=True)  # type: ignore[assignment]

    def value(self) -> wt.Timer:
        """The countdown and the limit.  ValueError (a sentence) when either
        can't be read."""
        text = self.countdown_var.get().strip() or "0"
        if not text.isdigit() or int(text) > 60:
            raise ValueError(t("webcam.countdown_is_whole_seconds"))
        return wt.Timer(int(text), wt.parse_limit(self.limit_var.get()))
