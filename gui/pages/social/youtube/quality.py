"""gui/pages/social/youtube/quality.py - the Quality page: what to save as, the
list of the video's qualities (filtered by height) with what the chosen one
means, and the download mode."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core.i18n import t, t_or
from core.ops import youtube as yto
from gui.kit.var import StringVar
from gui.pages.social.youtube.shared import (
    FORMAT_FILTERS,
    QUALITY_NOTES,
    SAVE_AS,
    TOP_CHOICES,
    format_rows,
)


class QualityPage(QObject):
    """The first page.  *on_save_as*, *on_filter* and *on_mode* are the person's
    own clicks (the settings keep the other pages in step); *sound* answers the
    sound format when sound only is chosen, else None."""

    page_part = True
    changed = Signal()

    def __init__(
        self,
        *,
        sound: Callable[[], str | None],
        on_save_as: Callable[[], object],
        on_filter: Callable[[], object],
        on_mode: Callable[[], object],
    ) -> None:
        super().__init__()
        self.options: list[tuple[str, str]] = []  # (label, yt-dlp format), once fetched
        self._sound = sound
        self._on = {"save_as": on_save_as, "filter": on_filter, "mode": on_mode}
        self.save_as = StringVar(SAVE_AS["mp4"])
        self.filter = StringVar("all")
        self.size = StringVar("")
        self.mode = StringVar("copy")
        self._shown: list[str] = []
        self._chosen = ""
        self._sound_only = False
        self._note = ""

    # ── what the QML shows ───────────────────────────────────────────
    def _g_vars(self) -> dict[str, QObject]:
        return {
            "save_as": self.save_as,
            "filter": self.filter,
            "size": self.size,
            "mode": self.mode,
        }

    def _g_choices(self) -> dict[str, Any]:
        return {
            "saveAs": list(SAVE_AS.values()),
            "filters": [{"value": k, "text": v} for k, v in FORMAT_FILTERS.items()],
            "modes": [
                {
                    "value": "copy",
                    "text": t("youtube.direct_copy_remux_to_chosen_container_no_re_enco"),
                },
                {
                    "value": "encode",
                    "text": t("youtube.re_encode_download_best_ffmpeg_with_encode_setti"),
                },
                {
                    "value": "audio",
                    "text": t("youtube.audio_only_yt_dlp_x_with_chosen_audio_format_bit"),
                },
            ],
        }

    def _g_rows(self) -> list[str]:
        if self._sound_only:
            return [t_or("youtube.best_sound", "Best sound the site has")]
        return self._shown or [t_or("youtube.fetch_info_first", "(fetch video info first)")]

    def _g_chosen(self) -> str:
        return self._g_rows()[0] if self._sound_only or not self._shown else self._chosen

    def _g_listed(self) -> bool:
        return bool(self._shown) and not self._sound_only

    def _g_note(self) -> str:
        return self._note

    qvars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    choices = Property("QVariantMap", _g_choices, constant=True)  # type: ignore[assignment]
    rows = Property("QVariantList", _g_rows, notify=changed)  # type: ignore[assignment]
    chosen = Property(str, _g_chosen, notify=changed)  # type: ignore[assignment]
    listed = Property(bool, _g_listed, notify=changed)  # type: ignore[assignment]
    note = Property(str, _g_note, notify=changed)  # type: ignore[assignment]

    @Slot(str)
    def clicked(self, what: str) -> None:
        """The person chose in "Save as", the filter or the Download Mode."""
        self._on[what]()

    @Slot(str)
    def pick(self, label: str) -> None:
        """A row of the list chosen."""
        self._chosen = label
        m = re.search(r"~([\d.]+\s*\w+)", label)
        self.size.set(f"~{m.group(1)}" if m else "")
        self.show_note()

    # ── the list ─────────────────────────────────────────────────────
    def current(self) -> str:
        """The row shown as chosen (as Tk's box.get())."""
        return self._g_chosen()

    def chosen_format(self) -> str:
        """The yt-dlp format of the chosen row, found by its label: the list may
        be filtered, so its position says nothing."""
        return dict(self.options).get(self._chosen, yto.SHARE)

    def _show_rows(self, labels: list[str]) -> None:
        self._shown = labels
        self._chosen = labels[0] if labels else ""
        self.size.set("")
        self.show_note()

    def show_formats(self, formats: list[dict[str, Any]]) -> None:
        if not formats:
            return
        self.options = format_rows(formats)
        self._show_rows([o[0] for o in self.options])

    def apply_filter(self) -> None:
        """Only the rows of the filter's height (the top choices always)."""
        flt = self.filter.get()
        if not self.options:
            return
        shown = [
            label
            for label, _fmt in self.options
            if flt in ("all", "audio") or label.startswith(f"{flt}p")
        ]
        self._show_rows(shown or [self.options[0][0]])

    def show_sound_only(self, sound_only: bool) -> None:
        """Sound only has no picture to choose: the list says so and waits."""
        was, self._sound_only = self._sound_only, sound_only
        if not sound_only and self.options and (was or self._chosen not in dict(self.options)):
            self.apply_filter()  # the list as it was before "Best sound" stood in it
        self.changed.emit()

    def show_note(self) -> None:
        """What the chosen row means (or that sound only takes the best sound)."""
        sound = self._sound()
        if sound is not None:
            text = QUALITY_NOTES["audio"].format(fmt=sound.upper())
        elif not self.options:
            text = ""
        else:
            fmt = self.chosen_format()
            code = next((c for c, f in dict(TOP_CHOICES).items() if f == fmt), "stream")
            text = QUALITY_NOTES[code]
        self._note = text
        self.changed.emit()
