"""gui/pages/transcoder/media_inspector.py - Media Inspector

A MediaInfo-style view of any media file: container, every stream (codec,
profile, resolution, frame rate, colour/HDR, bit depth, rotation, audio
layout, language, default/forced flags), chapters and tags, plus a frame
preview, the raw ffprobe JSON, and quick diagnostics (variable frame rate,
interlacing, HDR, rotation metadata, missing audio, odd dimensions).  "Check
for damage" decodes the whole file in the background and adds what went wrong.
"""

from __future__ import annotations

import json
import os
import threading
from functools import partial
from typing import Any

from PySide6.QtCore import Property, Signal, Slot
from PySide6.QtGui import QGuiApplication

from core import ffmpeg as ff
from core import media_check, media_notes, tasks, ui
from core.i18n import t, t_or
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.page import FileBox, Log, Page
from gui.kit.preview import Preview
from gui.kit.var import StringVar

MARKS = {"warn": "⚠ ", "info": "ℹ ", "ok": "✔ "}


class MediaInspectorPage(Page):
    TOOL = ToolId.MEDIA_INSPECTOR
    accepted_kinds = ("any",)

    shownChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.file_path = ""
        self.info: ff.MediaInfo | None = None
        self._stop_check: threading.Event | None = None  # set while a damage check runs
        self.check_report: media_check.CheckReport | None = None
        self._summary = t_or("inspector.drop_hint", "Open or drop a video, audio or image file.")
        self._summary_tone = ""
        self._notes: list[tuple[str, str]] = []
        self._rows: list[tuple[object, ...]] = []
        self._check_text = t("inspector.check_button")
        self.src_var = StringVar()
        self.src_var_box = FileBox(self.src_var, kind="any", on_change=self._typed, describe=False)
        self.preview = Preview(384, 216)
        self.format_txt = Log()
        self.chapters_txt = Log()
        self.tags_txt = Log()
        self.json_txt = Log()

    # what the QML shows ────────────────────────────────────────────────────
    def _g_summary(self) -> str:
        return self._summary

    def _g_tone(self) -> str:
        return self._summary_tone

    def _g_notes(self) -> list[dict[str, str]]:
        return [{"level": lvl, "text": msg} for lvl, msg in self._notes]

    def _g_rows(self) -> list[list[str]]:
        return [[str(v) for v in row] for row in self._rows]

    def _g_check(self) -> str:
        return self._check_text

    def _g_length(self) -> float:
        return self.info.duration if self.info is not None and self.info.has_video else 0.0

    def _g_loaded(self) -> bool:
        return self.info is not None

    summary = Property(str, _g_summary, notify=shownChanged)  # type: ignore[assignment]
    summaryTone = Property(str, _g_tone, notify=shownChanged)  # type: ignore[assignment]
    notes = Property("QVariantList", _g_notes, notify=shownChanged)  # type: ignore[assignment]
    rows = Property("QVariantList", _g_rows, notify=shownChanged)  # type: ignore[assignment]
    checkText = Property(str, _g_check, notify=shownChanged)  # type: ignore[assignment]
    length = Property(float, _g_length, notify=shownChanged)  # type: ignore[assignment]
    loaded = Property(bool, _g_loaded, notify=shownChanged)  # type: ignore[assignment]

    # ── reading a file ────────────────────────────────────────────────────────
    def _typed(self, path: str) -> None:
        if path != self.file_path:
            self.load_file(path)

    def load_file(self, path: str) -> bool:
        """Public entry point (also used by drag-and-drop and Open Recent).
        ffprobe runs in the background; the page fills in when it answers."""
        self._end_check()
        self.file_path = path
        self.src_var.set(path)
        self.info = None
        self._summary, self._summary_tone = t_or("inspector.reading", "Reading..."), "dim"
        self.shownChanged.emit()
        tasks.submit(
            partial(ff.probe, path, use_cache=False),
            on_done=partial(self._probed, path),
            on_error=partial(self._unreadable, path),
            name="Inspect",
        )
        return True

    def _probed(self, path: str, info: ff.MediaInfo) -> None:
        if path != self.file_path:  # another file was opened meanwhile
            return
        self.info = info
        self._populate(info)

    def _unreadable(self, path: str, exc: BaseException) -> None:
        if path != self.file_path:
            return
        self.info = None
        self._summary = t_or("inspector.unreadable", "Not a readable media file:") + f" {exc}"
        self._summary_tone = "bad"
        self._notes, self._rows = [], []
        for txt in (self.format_txt, self.chapters_txt, self.tags_txt, self.json_txt):
            txt.clear()
        self.preview.clear()
        self.shownChanged.emit()

    @staticmethod
    def _set_text(log: Log, text: str) -> None:
        log.clear()
        log.append(text)

    def _populate(self, info: ff.MediaInfo) -> None:
        name = os.path.basename(info.path)
        self._summary, self._summary_tone = f"{name}\n{info.summary()}", ""
        self._notes = media_notes.diagnose(info)
        self._rows = [media_notes.stream_row(s) for s in info.streams]
        self._set_text(self.format_txt, media_notes.container_text(info))
        self._set_text(self.chapters_txt, media_notes.chapters_text(info))
        self._set_text(self.tags_txt, media_notes.tags_text(info))
        self._set_text(self.json_txt, json.dumps(info.raw, indent=2, ensure_ascii=False))
        self.shownChanged.emit()
        if info.has_video:
            mid = 0.0 if info.is_image else min(info.duration * 0.25, 10.0)
            self.preview.load(info.path, duration=info.duration, at=mid)
        else:
            self.preview.load(info.path, duration=info.duration)

    # ── checking for damage ──────────────────────────────────────────────────
    @Slot()
    def check_damage(self) -> None:
        """Decode the whole file in the background and add what went wrong to the
        notes; pressed again while it runs, stop."""
        info = self.info
        if self._stop_check is not None:
            self._stop_check.set()
            return
        if info is None or info.is_image:
            return
        stop = self._stop_check = threading.Event()
        self._check_text = t("inspector.check_running", percent=0)
        self.shownChanged.emit()
        tasks.submit(
            partial(
                media_check.check,
                info.path,
                info.duration,
                cancel=stop.is_set,
                on_progress=partial(ui.call_soon, self._check_progress, stop),
            ),
            on_done=partial(self._checked, info, stop),
            on_error=partial(self._check_failed, stop),
            name="DamageCheck",
        )

    def _check_progress(self, stop: threading.Event, fraction: float) -> None:
        if stop is self._stop_check and not stop.is_set():
            self._check_text = t("inspector.check_running", percent=round(fraction * 100))
            self.shownChanged.emit()

    def _checked(
        self, info: ff.MediaInfo, stop: threading.Event, report: media_check.CheckReport
    ) -> None:
        if stop is not self._stop_check:  # another file was opened meanwhile
            return
        self._end_check()
        self.check_report = report
        self._notes = media_notes.diagnose(info) + media_check.notes(report, info)
        self.shownChanged.emit()

    def _check_failed(self, stop: threading.Event, exc: BaseException) -> None:
        if stop is self._stop_check:
            self._end_check()
            self._notes = [("warn", str(exc))]
            self.shownChanged.emit()

    def _end_check(self) -> None:
        """Stop a running check (if any) and give the button its name back."""
        if self._stop_check is not None:
            self._stop_check.set()
        self._stop_check = None
        self.check_report = None
        self._check_text = t("inspector.check_button")
        self.shownChanged.emit()

    # ── the report ────────────────────────────────────────────────────────────
    def notes_text(self) -> str:
        return "".join(MARKS.get(lvl, "") + msg + "\n" for lvl, msg in self._notes)

    def report_text(self) -> str:
        if not self.info:
            return ""
        parts: list[Any] = [self._summary, "", self.format_txt.text, "", "Streams:"]
        for vals in self._rows:
            parts.append("  #" + "  |  ".join(str(v) for v in vals if str(v)))
        parts += ["", "Notes:", self.notes_text()]
        return "\n".join(parts)

    @Slot()
    def copy_report(self) -> None:
        text = self.report_text()
        if text:
            QGuiApplication.clipboard().setText(text)
            self.log_debug("Media report copied")

    @Slot()
    def export_json(self) -> None:
        if not self.info:
            return
        default = os.path.splitext(os.path.basename(self.info.path))[0] + "_probe.json"
        out = dialogs.ask_save(
            default,
            kind="preset",
            defaultextension=".json",
            title=t_or("inspector.export_json", "Export JSON…"),
        )
        if out:
            with open(out, "w", encoding="utf-8") as fh:
                json.dump(self.info.raw, fh, indent=2, ensure_ascii=False)

    def on_hide(self) -> None:
        super().on_hide()
        self.preview.stop()
