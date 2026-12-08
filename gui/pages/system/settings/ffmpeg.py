"""Settings: the FFmpeg section (which programs the app uses, their versions, your
own FFmpeg) and the defaults for new jobs (quality, speed, sound, where renders
go, opening them after, what the app starts on)."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import settings as prefs
from core import tasks
from core.hardware import binaries_dir, get_local_version, open_in_explorer
from core.i18n import t, t_or
from core.settings import update
from core.settings_labels import START_CHOICES
from gui.kit import dialogs
from gui.kit.page import FolderBox
from gui.kit.var import BooleanVar, StringVar
from gui.kit.widgets import ChoiceBox
from gui.pages.system.settings.part import Part

PRESETS = (
    "ultrafast",
    "superfast",
    "veryfast",
    "faster",
    "fast",
    "medium",
    "slow",
    "slower",
    "veryslow",
)
AUDIO_RATES = ("96k", "128k", "192k", "256k", "320k")


def _versions() -> tuple[str, str]:
    """The FFmpeg in use: its version, and whose copy it is (runs a program)."""
    from core import updater
    from core.hardware import find_binary

    local = get_local_version()
    path = find_binary("ffmpeg") or ""
    where = (
        t_or("settings.bundled_with_the_app", "bundled with the app")
        if updater.is_app_managed(path)
        else f"your own copy: {path}"
    )
    return local, where


class FfmpegPart(Part):
    """Where the tools are, their versions, and your own FFmpeg."""

    versionChanged = Signal()

    def __init__(self, saved: dict[str, Any]) -> None:
        super().__init__()
        self.settings = saved  # the page's loaded settings
        self._local = t("advanced_settings.local_checking")
        self._where = t("advanced_settings.online_checking")
        self._asked = False
        self.ffmpeg_path_var = StringVar(saved.get("ffmpeg_path_override", ""))

    def on_show(self) -> None:
        if not self._asked:
            self._asked = True
            tasks.submit(_versions, on_done=self._checked, name="FFmpegVersion")

    def _checked(self, found: tuple[str, str]) -> None:
        local, where = found
        self._local = t("advanced_settings.ffmpeg_local", local=local)
        self._where = where
        self.versionChanged.emit()

    def _g_local(self) -> str:
        return self._local

    def _g_where(self) -> str:
        return self._where

    local = Property(str, _g_local, notify=versionChanged)  # type: ignore[assignment]
    where = Property(str, _g_where, notify=versionChanged)  # type: ignore[assignment]

    @Slot()
    def openBin(self) -> None:
        bin_dir = binaries_dir()
        if not open_in_explorer(bin_dir):
            dialogs.showinfo(t("advanced_settings.bin_folder"), bin_dir)

    @Slot()
    def browse(self) -> None:
        """Choose your own FFmpeg (saved at once, as 1.4 did)."""
        path = dialogs.ask_open("any", title=t("adv.ffmpeg_path_label"))
        if path:
            self.ffmpeg_path_var.set(path)
            self.settings["ffmpeg_path_override"] = path
            update({"ffmpeg_path_override": path})


class DefaultsPart(Part):
    """The defaults: quality, speed and sound for new jobs, the output folder,
    opening results, and the page the app starts on."""

    def __init__(self, saved: dict[str, Any], own_binary: Callable[[], str]) -> None:
        super().__init__()
        self._own_binary = own_binary  # the path typed in the FFmpeg section, saved with these
        self.settings = saved
        self._settings_vars: dict[str, StringVar] = {
            key: StringVar(saved.get(key, default))
            for key, default in (
                ("default_crf", "18"),
                ("default_preset", "fast"),
                ("default_audio_bitrate", "192k"),
            )
        }
        self.out_folder_var = StringVar(saved.get("default_output_folder", ""))
        self.out_folder_var_box = FolderBox(self.out_folder_var)
        self.auto_open_var = BooleanVar(saved.get("auto_open_output", False))
        self.start_box = ChoiceBox(START_CHOICES, prefs.START_PAGE.get())

    # what the QML shows ─────────────────────────────────────────────────────
    def _g_encoding(self) -> dict[str, QObject]:
        return dict(self._settings_vars)

    def _g_folder(self) -> QObject:
        return self.out_folder_var_box

    def _g_start(self) -> QObject:
        return self.start_box

    def _g_presets(self) -> list[str]:
        return list(PRESETS)

    def _g_rates(self) -> list[str]:
        return list(AUDIO_RATES)

    encoding = Property("QVariantMap", _g_encoding, constant=True)  # type: ignore[assignment]
    folder = Property(QObject, _g_folder, constant=True)  # type: ignore[assignment]
    start = Property(QObject, _g_start, constant=True)  # type: ignore[assignment]
    presets = Property("QVariantList", _g_presets, constant=True)  # type: ignore[assignment]
    audioRates = Property("QVariantList", _g_rates, constant=True)  # type: ignore[assignment]

    @Slot(result=bool)
    def save(self) -> bool:
        """Keep every default (and the FFmpeg typed in its section): False, with
        why, when your own FFmpeg isn't there."""
        changes: dict[str, object] = {key: var.get() for key, var in self._settings_vars.items()}
        changes["default_output_folder"] = self.out_folder_var.get()
        changes["auto_open_output"] = self.auto_open_var.get()
        changes["start_page"] = self.start_box.value.value
        override = self._own_binary()
        changes["ffmpeg_path_override"] = override
        override = override.strip()
        if override and not os.path.isfile(override):
            self.say(t("advanced_settings.ffmpeg_not_found_at_override", override=override), "bad")
            return False
        self.settings.update(changes)
        if update(changes):
            self.say(t("advanced_settings.settings_saved"), "ok")
            return True
        self.say(t("advanced_settings.save_failed"), "bad")
        return False
