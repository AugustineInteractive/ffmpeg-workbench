"""Settings: the Behaviour section - how the app works: the size of everything,
encoding and decoding on the graphics card, existing files, jobs at once,
notifications, sounds, file dialogs, updates.  Each change is saved at once.

"Decode video with" lists Automatic, the processor, and each way of decoding on
the graphics card found on this computer (core/hwdecode.py) - learned in the
background, so the list grows once that is known."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from functools import partial
from typing import Any, TypeVar

from PySide6.QtCore import Property, Signal

from core import hwdecode, settings
from core.errors import InputError
from core.i18n import Labels, t, t_or
from core.settings import VideoDecode
from core.settings_labels import DECODE_LABELS, EXISTING_LABELS, HW_LABELS, SCALES
from gui.kit.var import BooleanVar, StringVar, Var
from gui.pages.system.settings.part import Part

logger = logging.getLogger("crossfader.gui")

_T = TypeVar("_T")


def _choices(labels: Labels[Any], codes: Sequence[object] | None = None) -> list[dict[str, str]]:
    """A drop-down's choices as QML's Choice takes them: [{value: code, text: label}]."""
    return [{"value": str(c), "text": labels[c]} for c in (codes if codes is not None else labels)]


def decode_note(found: Sequence[VideoDecode] | None) -> str:
    """What was found for decoding (None: not known yet)."""
    if found is None:
        return t("behaviour.decode_looking")
    if not found:
        return t("behaviour.decode_none")
    return t("behaviour.decode_found", names=", ".join(DECODE_LABELS[c] for c in found))


class BehaviourPart(Part):
    """How the app works (see the module's docstring)."""

    decodeChanged = Signal()

    #: the tick boxes: (attribute, setting, key, English)
    CHECKS: tuple[tuple[str, settings.Setting[bool], str, str], ...] = (
        (
            "low_priority_var",
            settings.LOW_PRIORITY_JOBS,
            "behaviour.low_priority",
            "Run jobs at low priority (the computer stays quick)",
        ),
        (
            "notify_var",
            settings.NOTIFY_ON_COMPLETE,
            "behaviour.notify",
            "Tell me (desktop notification) when a job finishes",
        ),
        (
            "sound_var",
            settings.PLAY_STARTUP_SOUND,
            "behaviour.sound",
            "Play the sound when the app opens",
        ),
        (
            "native_dialogs_var",
            settings.NATIVE_DIALOGS,
            "behaviour.native_dialogs",
            "Use the system's own Open / Save windows",
        ),
        (
            "updates_var",
            settings.CHECK_UPDATES,
            "behaviour.updates",
            "Check for new versions of FFmpeg and yt-dlp",
        ),
    )

    def __init__(self) -> None:
        super().__init__()
        self.scale_var = StringVar(settings.UI_SCALE.get())
        self.hw_var = StringVar(settings.HW_ENCODE.get())
        self.decode_var = StringVar(str(settings.HW_DECODE.get()))
        self.existing_var = StringVar(settings.OVERWRITE_POLICY.get())
        self.jobs_var = StringVar(str(settings.MAX_PARALLEL_JOBS.get()))
        self._watch(self.scale_var, settings.UI_SCALE, str, restart=True)
        self._watch(self.hw_var, settings.HW_ENCODE, str)
        self._watch(self.decode_var, settings.HW_DECODE, VideoDecode)
        self._watch(self.existing_var, settings.OVERWRITE_POLICY, str)
        self._watch(self.jobs_var, settings.MAX_PARALLEL_JOBS, int)
        for attr, setting, _key, _english in self.CHECKS:
            var = BooleanVar(setting.get())
            setattr(self, attr, var)
            self._watch(var, setting, bool)
        self._found = hwdecode.peek_working()
        if self._found is None:
            hwdecode.when_known(self._known)

    def _watch(
        self, var: Var[Any], setting: settings.Setting[Any], kind: Any, *, restart: bool = False
    ) -> None:
        var.trace_add("write", partial(self._changed, var, setting, kind, restart))

    def _changed(
        self,
        var: Var[Any],
        setting: settings.Setting[Any],
        kind: Any,
        restart: bool,
        *_: object,
    ) -> None:
        try:
            value = kind(var.get())
        except ValueError:
            self.say(t_or("behaviour.saved", "Saved."), "")
            return
        self.save(setting, value, restart=restart)

    def save(self, setting: settings.Setting[_T], value: _T, *, restart: bool = False) -> bool:
        """Keep *value* (False, with why, when the setting can't take it)."""
        try:
            setting.set(value)
        except InputError as exc:
            self.say(str(exc), "bad")
            return False
        text = t_or("behaviour.saved", "Saved.")
        if restart:
            text += "  " + t_or("behaviour.restart", "Restart the app to see the new size.")
        self.say(text, "ok")
        return True

    # decoding ───────────────────────────────────────────────────────────────
    def _known(self, found: tuple[VideoDecode, ...]) -> None:
        self._found = found
        self.decodeChanged.emit()

    def decode_codes(self) -> list[VideoDecode]:
        """Automatic, the processor, then each API found (and the one chosen before,
        when it isn't found now)."""
        codes = [VideoDecode.AUTO, VideoDecode.CPU, *(self._found or ())]
        current = settings.HW_DECODE.get()
        if current not in codes:
            codes.append(current)
        return codes

    def decode_choices(self) -> list[dict[str, str]]:
        return _choices(DECODE_LABELS, self.decode_codes())

    def decode_note(self) -> str:
        return decode_note(self._found)

    def _g_decode(self) -> list[dict[str, str]]:
        return self.decode_choices()

    def _g_note(self) -> str:
        return self.decode_note()

    decodeChoices = Property("QVariantList", _g_decode, notify=decodeChanged)  # type: ignore[assignment]
    decodeNote = Property(str, _g_note, notify=decodeChanged)  # type: ignore[assignment]

    # the other choices, in the language now (QML re-reads them when it changes)
    def _g_scales(self) -> list[str]:
        shown: list[str] = list(SCALES)
        if self.scale_var.get() not in shown:
            shown.append(self.scale_var.get())
        return shown

    def _g_hw(self) -> list[dict[str, str]]:
        return _choices(HW_LABELS)

    def _g_existing(self) -> list[dict[str, str]]:
        return _choices(EXISTING_LABELS)

    def _g_jobs(self) -> list[str]:
        return ["1", "2", "3", "4"]

    def _g_checks(self) -> list[dict[str, str]]:
        return [{"name": a, "text": t_or(k, e)} for a, _s, k, e in self.CHECKS]

    scales = Property("QVariantList", _g_scales, constant=True)  # type: ignore[assignment]
    hwChoices = Property("QVariantList", _g_hw, constant=True)  # type: ignore[assignment]
    existingChoices = Property("QVariantList", _g_existing, constant=True)  # type: ignore[assignment]
    jobChoices = Property("QVariantList", _g_jobs, constant=True)  # type: ignore[assignment]
    checks = Property("QVariantList", _g_checks, constant=True)  # type: ignore[assignment]
