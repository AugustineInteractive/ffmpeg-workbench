"""gui/pages/social/subtitle_editor/preview.py - the Subtitle Editor's video with
the subtitles as they are now drawn on it (a frame at any moment, or a line
played live), and its "Move lines" box."""

from __future__ import annotations

import contextlib
import os
import shutil
from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import subdoc
from core.i18n import Labels, t
from core.ops import subedit as se
from core.paths import temp_dir
from core.subdoc import SubDoc
from gui.kit import common, dialogs
from gui.kit.preview import Preview
from gui.kit.timeline import snap
from gui.kit.var import DoubleVar, StringVar

SCOPES = Labels(
    "subtitle_editor.scope",
    {
        "selected": "The chosen lines",
        "from_here": "From the chosen line to the end",
        "all": "Every line",
    },
)


class SubPreview(QObject):
    """The preview (see the module's docstring)."""

    page_part = True
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.view = Preview(480, 270)
        self.view.on_play_end = self._play_ended
        self.duration = 0.0
        self.fps = 30.0
        self.pos_var = DoubleVar(0.0)
        self._note = t("subtitle_editor.no_video")
        self._playing = False
        self._work: str | None = None
        self._files: list[str] = []  # the copies drawn on the preview, newest last
        self._made = 0
        self.pos_var.trace_add("write", lambda *_: self._moved())

    def _g_view(self) -> QObject:
        return self.view

    def _g_note(self) -> str:
        return self._note

    def _g_length(self) -> float:
        return self.duration

    def _g_playing(self) -> bool:
        return self._playing

    def _g_pos(self) -> QObject:
        return self.pos_var

    frames = Property(QObject, _g_view, constant=True)  # type: ignore[assignment]
    note = Property(str, _g_note, notify=changed)  # type: ignore[assignment]
    length = Property(float, _g_length, notify=changed)  # type: ignore[assignment]
    playing = Property(bool, _g_playing, notify=changed)  # type: ignore[assignment]
    posVar = Property(QObject, _g_pos, constant=True)  # type: ignore[assignment]

    def _moved(self) -> None:
        if not self._playing:
            self.view.show(self.position)

    # ── the video ────────────────────────────────────────────────────
    def load(self, path: str, duration: float, at: float, fps: float = 30.0) -> None:
        self.duration = max(duration, 0.01)
        self.fps = fps or 30.0
        self._note = ""
        self.view.load(path, duration, at)
        self.pos_var.set(min(at, self.duration))
        self.changed.emit()

    def unusable(self, message: str) -> None:
        self.view.clear()
        self.duration = 0.0
        self._note = message
        self.changed.emit()

    @property
    def has_video(self) -> bool:
        return self.view.path is not None and self.duration > 0

    @property
    def position(self) -> float:
        return float(self.pos_var.get())

    def seek(self, seconds: float) -> None:
        if self.has_video:
            self.pos_var.set(min(max(0.0, seconds), self.duration))

    @Slot(int, int)
    def stepBy(self, frames: int, seconds: int) -> None:
        """, and . a frame either way; with Shift, a second."""
        self.seek(snap(self.position + seconds, self.fps, frames))

    # ── playing one line ─────────────────────────────────────────────
    def play(self, start: float, end: float) -> None:
        """Play from *start* to a little after *end*, once (again: stop)."""
        if self._playing:
            self.view.stop()
            self._play_ended()
            return
        if not self.has_video:
            return
        self.seek(start)
        self.view.play(seconds=max(0.5, end - start + 0.3), loop=False)
        self._playing = True
        self.changed.emit()

    def _play_ended(self) -> None:
        self._playing = False
        self.changed.emit()

    # ── the subtitles drawn on it ────────────────────────────────────
    def show_doc(self, doc: SubDoc) -> None:
        """Draw *doc* as it is now (a fresh copy each time: a frame still being
        made keeps reading the copy it started with)."""
        if self._work is None:
            self._work = temp_dir("subeditor_")
        self._made += 1
        path = os.path.join(self._work, f"preview_{self._made}.{doc.fmt.value}")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(subdoc.render(doc))
        self._files.append(path)
        for old in self._files[:-3]:
            with contextlib.suppress(OSError):
                os.remove(old)
        self._files = self._files[-3:]
        self.view.set_filter(se.preview_filter(path), keep_time=True)

    def drawn(self) -> str:
        """The copy of the subtitles drawn now ("" before any)."""
        return self._files[-1] if self._files else ""

    def close(self) -> None:
        self.view.stop()
        if self._work:
            shutil.rmtree(self._work, ignore_errors=True)
            self._work = None
            self._files = []


class ShiftBox(QObject):
    """Move the chosen lines, those from the chosen one on, or all of them,
    earlier or later; *on_shift(by_ms, scope)* does it."""

    page_part = True

    def __init__(self, on_shift: Callable[[int, str], object]) -> None:
        super().__init__()
        self._on_shift = on_shift
        self.amount_var = StringVar("0.5")
        self.scope_var = StringVar("selected")

    def _g_scopes(self) -> list[dict[str, str]]:
        return [{"value": k, "text": v} for k, v in SCOPES.items()]

    def _g_amount(self) -> QObject:
        return self.amount_var

    def _g_scope(self) -> QObject:
        return self.scope_var

    scopes = Property("QVariantList", _g_scopes, constant=True)  # type: ignore[assignment]
    amountVar = Property(QObject, _g_amount, constant=True)  # type: ignore[assignment]
    scopeVar = Property(QObject, _g_scope, constant=True)  # type: ignore[assignment]

    def amount(self) -> int:
        """How far to move, in ms (ValueError with a sentence for a bad number)."""
        limit = se.MAX_SHIFT / 1000
        seconds = common.number(
            self.amount_var.get().strip() or "0", t("subtitle_editor.move_by"), 0, limit
        )
        return round(seconds * 1000)

    @Slot(int)
    def go(self, sign: int) -> None:
        try:
            by = self.amount()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        self._on_shift(sign * by, self.scope_var.get())
