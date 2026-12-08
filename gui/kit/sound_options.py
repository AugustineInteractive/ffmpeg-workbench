"""gui/kit/sound_options.py - the sound options of a tool that re-encodes a film:
what becomes of 5.1 / 7.1 sound (kept, or mixed down to stereo with clear
dialogue or Pro Logic II) and whether AC-3 / E-AC-3 / DTS / TrueHD pass through
untouched.  What they mean is core/audio_keep.py.  QML: ``SoundOptions { sound:
page.parts.sound }``."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal

from core import audio_keep
from core import ffmpeg as ff
from core.audio_keep import SURROUND_LABELS, Surround
from core.i18n import t
from gui.kit.var import BooleanVar
from gui.kit.widgets import ChoiceBox


class SoundOptions(QObject):
    page_part = True
    changed = Signal()

    def __init__(self, *, passthrough: bool = True) -> None:
        super().__init__()
        self.surround = ChoiceBox(SURROUND_LABELS, Surround.KEEP)
        self.passthrough = BooleanVar(False)
        self._offer_passthrough = passthrough
        self._found = ""

    def choice(self) -> Surround:
        return self.surround.value

    def pass_through(self) -> bool:
        return bool(self.passthrough.get())

    def show_source(self, info: ff.MediaInfo | None) -> None:
        """Say what sound the chosen file has."""
        what = audio_keep.describe(info) if info is not None else ""
        self._found = t("audio_keep.this_file", what=what) if what else ""
        self.changed.emit()

    def _g_surround(self) -> QObject:
        return self.surround

    def _g_pass(self) -> QObject:
        return self.passthrough

    def _g_offer(self) -> bool:
        return self._offer_passthrough

    def _g_found(self) -> str:
        return self._found

    surroundBox = Property(QObject, _g_surround, constant=True)  # type: ignore[assignment]
    passVar = Property(QObject, _g_pass, constant=True)  # type: ignore[assignment]
    offerPassthrough = Property(bool, _g_offer, constant=True)  # type: ignore[assignment]
    found = Property(str, _g_found, notify=changed)  # type: ignore[assignment]
