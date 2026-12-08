"""Crossfader: one clip of the list - the file, what it is (or why it can't be
used), and the transition into it."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal

from core import ffmpeg as ff
from core.i18n import t
from core.ops.crossfader import Clip
from gui.kit.var import StringVar


class ClipRow(QObject):
    """A clip's row: *path* typed or chosen, *trans* its transition (from the one before)."""

    changed = Signal()

    def __init__(self, path: str, transition: str) -> None:
        super().__init__()
        self.var = StringVar(path)
        self.trans_var = StringVar(transition)
        self.clip: Clip | None = None
        self._note = t("common.no_file_loaded")
        self._bad = False
        self._number = 0

    def read(self) -> bool:
        """Look at the file now in the box; True when it changed."""
        path = self.var.get().strip()
        current = self.clip.path if self.clip else ""
        if path == current and (path or not self.clip):
            return False
        self.clip, self._bad = None, False
        if not path:
            self._note = t("common.no_file_loaded")
        else:
            try:
                self.clip = Clip.from_info(ff.probe(path))
                self._note = self.clip.summary
            except (ff.ProbeError, ValueError) as exc:
                self._note, self._bad = str(exc)[:90], True
        self.changed.emit()
        return True

    def clear(self) -> None:
        self.var.set("")
        self.read()

    def set_number(self, number: int) -> None:
        self._number = number
        self.changed.emit()

    def _g_note(self) -> str:
        return self._note

    def _g_bad(self) -> bool:
        return self._bad

    def _g_number(self) -> int:
        return self._number

    def _g_path(self) -> QObject:
        return self.var

    def _g_trans(self) -> QObject:
        return self.trans_var

    note = Property(str, _g_note, notify=changed)  # type: ignore[assignment]
    bad = Property(bool, _g_bad, notify=changed)  # type: ignore[assignment]
    number = Property(int, _g_number, notify=changed)  # type: ignore[assignment]
    pathVar = Property(QObject, _g_path, constant=True)  # type: ignore[assignment]
    transVar = Property(QObject, _g_trans, constant=True)  # type: ignore[assignment]


class FadeEnds:
    """The fade at the very start and end of the result (kept as 1.4 kept it:
    the page's ``transition.ends_var``)."""

    def __init__(self) -> None:
        self.ends_var = StringVar("0.0")

    def ends(self) -> float:
        """The fade at the very start and end, in seconds (0: none, or not a number)."""
        try:
            return max(0.0, float(self.ends_var.get().strip().replace(",", ".") or 0))
        except ValueError:
            return 0.0
