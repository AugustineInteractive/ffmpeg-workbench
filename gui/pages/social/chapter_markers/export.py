"""gui/pages/social/chapter_markers/export.py - the Chapter Markers' "Export" box
and its "Timeline" scrubber.

ExportBox: the chapter list copied for a description, saved as text, subtitles,
WebVTT or JSON (the writing is core/ops/chapters.py).  Scrubber: where in the
video the next chapter goes - a position, a time to jump to, quick jumps."""

from __future__ import annotations

import json
import os
from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtGui import QGuiApplication

from core import ffmpeg as ff
from core.i18n import t
from core.ops import chapters as cm
from core.ops.chapters import Chapter, fmt_yt
from gui.kit import dialogs
from gui.kit.var import DoubleVar, StringVar


class Scrubber(QObject):
    """The "Timeline" box: the position, where it is, a time to jump to, quick jumps."""

    page_part = True
    changed = Signal()

    def __init__(self, duration: Callable[[], float]) -> None:
        super().__init__()
        self._duration = duration
        self.pos_var = DoubleVar(0.0)
        self.jump = StringVar()
        self.pos_var.trace_add("write", lambda *_: self.changed.emit())

    @property
    def position(self) -> float:
        return float(self.pos_var.get())

    def _g_label(self) -> str:
        return fmt_yt(self.position)

    def _g_length(self) -> float:
        return self._duration()

    def _g_pos(self) -> QObject:
        return self.pos_var

    def _g_jump(self) -> QObject:
        return self.jump

    label = Property(str, _g_label, notify=changed)  # type: ignore[assignment]
    length = Property(float, _g_length, notify=changed)  # type: ignore[assignment]
    posVar = Property(QObject, _g_pos, constant=True)  # type: ignore[assignment]
    jumpVar = Property(QObject, _g_jump, constant=True)  # type: ignore[assignment]

    def refresh(self) -> None:
        """The video (its length) changed."""
        self.pos_var.set(min(self.position, self._duration()))
        self.changed.emit()

    @Slot()
    def go(self) -> None:
        try:
            secs = ff.parse_time(self.jump.get())
        except ValueError:
            return
        self.pos_var.set(max(0.0, min(secs, self._duration())))

    @Slot(int)
    def jumpPct(self, pct: int) -> None:
        self.pos_var.set(self._duration() * pct / 100)


class ExportBox(QObject):
    """The "Export" box (see the module's docstring)."""

    page_part = True

    def __init__(
        self, chapters: Callable[[], list[Chapter]], duration: Callable[[], float]
    ) -> None:
        super().__init__()
        self._chapters = chapters
        self._duration = duration

    @Slot()
    def copyText(self) -> None:
        board = QGuiApplication.clipboard()
        if board is not None:
            board.setText(cm.youtube_text(self._chapters()))
        dialogs.showinfo(t("msg.copied_title"), t("msg.chapters_copied"))

    def _write(self, ext: str, kind: str, text: str) -> str:
        """*text* saved where the person says; the file's name, "" when nothing was chosen."""
        p = dialogs.ask_save("", kind=kind, defaultextension=ext)
        if not p:
            return ""
        if not os.path.splitext(p)[1]:
            p += ext
        try:
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        except OSError as exc:
            dialogs.showerror(t("common.error"), str(exc))
            return ""
        return os.path.basename(p)

    @Slot()
    def saveTxt(self) -> None:
        name = self._write(".txt", "text", cm.youtube_text(self._chapters()) + "\n")
        if name:
            dialogs.showinfo(t("presets.saved"), t("chapter_markers.saved_to_p", p=name))

    @Slot()
    def saveSrt(self) -> None:
        name = self._write(".srt", "subtitle", cm.srt_text(self._chapters(), self._duration()))
        if name:
            dialogs.showinfo(t("presets.saved"), t("chapter_markers.srt_saved_to_p", p=name))

    @Slot()
    def saveVtt(self) -> None:
        name = self._write(".vtt", "subtitle", cm.vtt_text(self._chapters(), self._duration()))
        if name:
            dialogs.showinfo(t("presets.saved"), t("chapter_markers.vtt_saved_to_p", p=name))

    @Slot()
    def saveJson(self) -> None:
        text = json.dumps(cm.json_data(self._chapters()), indent=2, ensure_ascii=False)
        name = self._write(".json", "preset", text)
        if name:
            dialogs.showinfo(t("presets.saved"), t("chapter_markers.json_saved_to_p", p=name))
