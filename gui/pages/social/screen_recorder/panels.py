"""Screen Recorder: the Advanced tab's boxes - what to record, the picture, the
sound, where the file goes, when it stops by itself, the global hotkey - and
what happens before a recording starts.  Each owns its settings (kept under
the names 1.4 saved them by: ``sources.mode``, ``video.crf``...) and hands
the page plain values."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from enum import StrEnum
from typing import NamedTuple

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import recorder, tasks
from core.encoders import VideoEncode
from core.i18n import Labels, t, t_or
from core.recorder import Region
from core.win_desktop import HOTKEYS, GlobalHotkey
from gui.kit import dialogs
from gui.kit.page import FolderBox
from gui.kit.part import Part
from gui.kit.var import BooleanVar, IntVar, StringVar
from gui.kit.widgets import ChoiceBox

#: a line in the page's log
Say = Callable[[str], object]

#: the audio-device lists' entries that aren't devices (the rest are the devices' names)
NO_AUDIO = "None"
LOADING_DEVICES = "Loading devices..."
FPS = ("24", "30", "60", "120")
PRESETS = ("ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow")
AUDIO_CODECS = ("aac", "flac", "libopus", "pcm_s16le")
CONTAINERS = (".mp4", ".mkv", ".mov")


class RecordCodec(StrEnum):
    AUTO = "auto"
    X264 = "x264"
    X265 = "x265"
    NVENC_H264 = "nvenc_h264"
    NVENC_HEVC = "nvenc_hevc"
    AMF_H264 = "amf_h264"
    SVTAV1 = "svtav1"


class Chroma(StrEnum):
    STANDARD = "yuv420p"
    FULL = "yuv444p"  # every pixel's own colour: sharper text, bigger files


class _RecordCodecInfo(NamedTuple):
    label: str
    codec: str
    hw: str


#: codec choice -> (what the drop-down shows, codec family, hardware)
RECORD_CODECS = {
    RecordCodec.AUTO: _RecordCodecInfo("Auto (GPU when available)", "h264", "auto"),
    RecordCodec.X264: _RecordCodecInfo("libx264 (CPU - High Compatibility)", "h264", "off"),
    RecordCodec.X265: _RecordCodecInfo("libx265 (CPU - High Efficiency)", "hevc", "off"),
    RecordCodec.NVENC_H264: _RecordCodecInfo("h264_nvenc (NVIDIA GPU)", "h264", "nvenc"),
    RecordCodec.NVENC_HEVC: _RecordCodecInfo("hevc_nvenc (NVIDIA GPU)", "hevc", "nvenc"),
    RecordCodec.AMF_H264: _RecordCodecInfo("h264_amf (AMD GPU)", "h264", "amf"),
    RecordCodec.SVTAV1: _RecordCodecInfo("libsvtav1 (AV1 - Next Gen)", "av1", "off"),
}
CODEC_LABELS = Labels(
    "screen_recorder.codecs", {c: spec.label for c, spec in RECORD_CODECS.items()}
)


class Target(NamedTuple):
    """What the Advanced tab records: an area (or a picked window's bounds), or
    a window by its title."""

    region: Region | None
    window: str


class SourcePanel(Part):
    """Full screen (or an area of it) or one window.  *pick(what)* asks the
    window for an area ("area") or a click on a window ("window")."""

    changed = Signal()

    def __init__(self, say: Say, pick: Callable[[str], object]) -> None:
        super().__init__()
        self._say = say
        self._pick = pick
        self.mode = StringVar("desktop")  # "desktop" | "window"
        self.window_title = StringVar("")  # empty = full screen / region
        self.region: Region | None = None  # (x, y, w, h) - screen area
        self.window_rect: Region | None = None  # picked window bounds
        self._region_text = t("screen_recorder.current_full_screen").strip()
        self._window_text = ""

    def _g_region(self) -> str:
        return self._region_text

    def _g_window(self) -> str:
        return self._window_text

    def _g_has_region(self) -> bool:
        return self.region is not None

    regionText = Property(str, _g_region, notify=changed)  # type: ignore[assignment]
    windowText = Property(str, _g_window, notify=changed)  # type: ignore[assignment]
    hasRegion = Property(bool, _g_has_region, notify=changed)  # type: ignore[assignment]

    @Slot()
    def pick_area(self) -> None:
        self._pick("area")

    def set_region(self, x: int, y: int, w: int, h: int) -> None:
        self.region = (x, y, w, h)
        self._region_text = t("screen_recorder.w_h_at_x_y", w=w, h=h, x=x, y=y).strip()
        self.changed.emit()
        self._say(t("screen_recorder.target_region_w_h_at_offset_x", w=w, h=h, x=x, y=y))

    @Slot()
    def reset_area(self) -> None:
        self.region = None
        self._region_text = t("screen_recorder.current_full_screen").strip()
        self.changed.emit()

    @Slot()
    def pick_window(self) -> None:
        if sys.platform != "win32":
            dialogs.showinfo(t("msg.os_limitation_title"), t("msg.window_capture_windows_only"))
            return
        self._pick("window")

    def set_window(self, title: str, rect: Region | None = None) -> None:
        self.window_title.set(title)
        self.window_rect = rect
        self._window_text = f"✔ {title[:40]}"
        self.changed.emit()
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


class VideoPanel(Part):
    """The codec, frame rate, quality, colour detail and encoder speed."""

    def __init__(self) -> None:
        super().__init__()
        self.fps = StringVar("60")
        self.preset = StringVar("superfast")
        self.crf = IntVar(18)
        self.vcodec = ChoiceBox({c: CODEC_LABELS[c] for c in RECORD_CODECS}, RecordCodec.AUTO)
        self.chroma = ChoiceBox(
            {
                Chroma.STANDARD: t_or("screen_recorder.chroma_standard", "yuv420p (Standard)"),
                Chroma.FULL: t_or(
                    "screen_recorder.chroma_full", "yuv444p (Full Color, large file)"
                ),
            },
            Chroma.STANDARD,
        )

    def _g_vcodec(self) -> QObject:
        return self.vcodec

    def _g_chroma(self) -> QObject:
        return self.chroma

    def _g_fps(self) -> list[str]:
        return list(FPS)

    def _g_presets(self) -> list[str]:
        return list(PRESETS)

    codecBox = Property(QObject, _g_vcodec, constant=True)  # type: ignore[assignment]
    chromaBox = Property(QObject, _g_chroma, constant=True)  # type: ignore[assignment]
    fpsChoices = Property("QVariantList", _g_fps, constant=True)  # type: ignore[assignment]
    presetChoices = Property("QVariantList", _g_presets, constant=True)  # type: ignore[assignment]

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


class AudioPanel(Part):
    """Two sound sources (found in the background), the sound codec, the mouse
    pointer and the container."""

    changed = Signal()

    def __init__(self, find: bool = True) -> None:
        super().__init__()
        self.src1 = StringVar(NO_AUDIO)
        self.src2 = StringVar(NO_AUDIO)
        self.acodec = StringVar("aac")
        self.container = StringVar(".mp4")
        self.cursor = BooleanVar(True)
        self._ids: dict[str, str] = {}  # what a source is called -> its device
        self._labels: list[str] = [LOADING_DEVICES]
        if find:
            tasks.submit(recorder.audio_sources, on_done=self.show_devices, name="AudioSources")

    def _g_labels(self) -> list[str]:
        return list(self._labels)

    def _g_codecs(self) -> list[str]:
        return list(AUDIO_CODECS)

    def _g_containers(self) -> list[str]:
        return list(CONTAINERS)

    devices = Property("QVariantList", _g_labels, notify=changed)  # type: ignore[assignment]
    codecChoices = Property("QVariantList", _g_codecs, constant=True)  # type: ignore[assignment]
    containerChoices = Property("QVariantList", _g_containers, constant=True)  # type: ignore[assignment]

    def show_devices(self, sources: list[tuple[str, str]]) -> None:
        self._ids = {label: sid for sid, label in sources}
        self._labels = [NO_AUDIO] + [label for _sid, label in sources]
        self.changed.emit()
        system = recorder.system_sound_source(sources)
        self.src1.set(next((label for sid, label in sources if sid == system), NO_AUDIO))
        self.src2.set(NO_AUDIO)

    def _device(self, var: StringVar) -> str:
        label = var.get()
        if not label or label in (NO_AUDIO, LOADING_DEVICES):
            return ""
        return self._ids.get(label, label)

    def sources(self, *, both: bool = True) -> list[str]:
        """The chosen sources' devices (just the first, for Simple mode)."""
        chosen = (self.src1, self.src2) if both else (self.src1,)
        return [d for d in (self._device(v) for v in chosen) if d]


class OutputPanel(Part):
    """The folder recordings go to and their names ({date}, {time}, {counter})."""

    def __init__(self) -> None:
        super().__init__()
        self.folder = StringVar(os.path.join(os.path.expanduser("~"), "Desktop"))
        self.template = StringVar("StudioCapture_{date}_{time}")
        self.folder_row = FolderBox(self.folder)

    def _g_box(self) -> QObject:
        return self.folder_row

    folderBox = Property(QObject, _g_box, constant=True)  # type: ignore[assignment]

    def path(self, ext: str) -> str:
        """A new recording's file (its folder made)."""
        folder = self.folder.get().strip() or recorder.default_folder()
        os.makedirs(folder, exist_ok=True)
        return recorder.recording_name(folder, self.template.get(), ext)


class AutoStopPanel(Part):
    """Stop by itself after a set time."""

    def __init__(self) -> None:
        super().__init__()
        self.on = BooleanVar(False)
        self.hh = StringVar("00")
        self.mm = StringVar("05")
        self.ss = StringVar("00")

    def seconds(self) -> int | None:
        """The time to stop after (None: until stopped).  ValueError when it isn't
        whole numbers."""
        if not self.on.get():
            return None
        return recorder.auto_stop(self.hh.get(), self.mm.get(), self.ss.get())


class HotkeyPanel(Part):
    """Tick to listen for the chosen key anywhere (Windows); *pressed* runs on
    the window's thread."""

    changed = Signal()

    def __init__(self, say: Say, pressed: Callable[[], object]) -> None:
        super().__init__()
        self._say = say
        self._pressed = pressed
        self.key = StringVar("Alt+F9")
        self.enabled = BooleanVar(False)
        self._hotkey = GlobalHotkey()
        self._status = t("screen_recorder.inactive").strip()

    def _g_status(self) -> str:
        return self._status

    def _g_active(self) -> bool:
        return self._hotkey.active

    def _g_keys(self) -> list[str]:
        return list(HOTKEYS)

    status = Property(str, _g_status, notify=changed)  # type: ignore[assignment]
    active = Property(bool, _g_active, notify=changed)  # type: ignore[assignment]
    keyChoices = Property("QVariantList", _g_keys, constant=True)  # type: ignore[assignment]

    @Slot()
    def toggled(self) -> None:
        """The tick was clicked."""
        if self.enabled.get():
            self.start()
        else:
            self.stop()

    def start(self) -> None:
        from core import ui

        if sys.platform != "win32":
            dialogs.showinfo(t("msg.unsupported_title"), t("msg.hotkeys_windows_only"))
            self.enabled.set(False)
            return
        key_name = self.key.get()
        if not self._hotkey.start(key_name, lambda: ui.call_soon(self._pressed)):
            dialogs.showerror(
                t("common.error"),
                t(
                    "screen_recorder.could_not_register_key_name_another_application",
                    key_name=key_name,
                ),
            )
            self.enabled.set(False)
            return
        self._status = t("screen_recorder.key_name_active", key_name=key_name).strip()
        self.changed.emit()
        self._say(t("screen_recorder.global_hotkey_key_name_registered", key_name=key_name))

    def stop(self) -> None:
        was_active = self._hotkey.stop()
        self._status = t("screen_recorder.inactive").strip()
        self.changed.emit()
        if was_active:
            self._say(t("log.screen_recorder.global_hotkey_unregistered"))


class Before(NamedTuple):
    """*countdown* seconds before recording; *hide* the window while it records."""

    countdown: int = 0
    hide: bool = False


class BeforePanel(Part):
    """The row under Stop (both tabs): count down [3] s, hide this window."""

    def __init__(self) -> None:
        super().__init__()
        self.countdown = StringVar("0")
        self.hide = BooleanVar(False)

    def _g_counts(self) -> list[str]:
        return [str(s) for s in recorder.COUNTDOWNS]

    countdownChoices = Property("QVariantList", _g_counts, constant=True)  # type: ignore[assignment]

    def value(self) -> Before:
        """ValueError (a sentence) when the countdown can't be read."""
        return Before(recorder.countdown(self.countdown.get()), self.hide.get())
