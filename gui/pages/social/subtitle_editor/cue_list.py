"""gui/pages/social/subtitle_editor/cue_list.py - the Subtitle Editor's list of
lines: number, start, end and words, with lines that overlap another one
marked.  A list model for the QML's ListView; the chosen lines are kept here
(click, Ctrl+click, Shift+click), *on_select()* is told when they change."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from PySide6.QtCore import (
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QPersistentModelIndex,
    Qt,
    Signal,
    Slot,
)

from core import ffmpeg as ff
from core.subdoc import Cue, SubDoc

ROLES = ("number", "start", "end", "words", "overlap", "chosen")
_ROLE = {name: Qt.ItemDataRole.UserRole + 1 + i for i, name in enumerate(ROLES)}

Index = QModelIndex | QPersistentModelIndex


def one_row(text: str) -> str:
    return "  ⏎  ".join(row for row in text.split("\n"))


class CueList(QAbstractListModel):
    """The lines of a document (see the module's docstring)."""

    page_part = True
    selectionChanged = Signal()

    def __init__(self, on_select: Callable[[], object]) -> None:
        super().__init__()
        self._on_select = on_select
        self._shown: tuple[Cue, ...] = ()
        self._marked: frozenset[int] = frozenset()
        self._chosen: list[int] = []
        self._anchor: int | None = None

    # ── the model ────────────────────────────────────────────────────
    def rowCount(self, parent: Index | None = None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self._shown)

    def roleNames(self) -> dict[int, QByteArray]:
        return {role: QByteArray(name.encode()) for name, role in _ROLE.items()}

    @staticmethod
    def role(name: str) -> int:
        """The role a column is read with ("number", "start", "end", "words", ...)."""
        return _ROLE[name]

    def data(self, index: Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        row = index.row()
        if not 0 <= row < len(self._shown):
            return None
        c = self._shown[row]
        values: dict[int, Any] = {
            _ROLE["number"]: row + 1,
            _ROLE["start"]: ff.format_time(c.start / 1000, always_hours=True),
            _ROLE["end"]: ff.format_time(c.end / 1000, always_hours=True),
            _ROLE["words"]: one_row(c.text),
            _ROLE["overlap"]: row in self._marked,
            _ROLE["chosen"]: row in self._chosen,
        }
        return values.get(role)

    # ── showing a document ───────────────────────────────────────────
    def fill(self, doc: SubDoc, overlaps: frozenset[int], select: Sequence[int]) -> None:
        """Show *doc* (only the rows that changed, when the count is the same)
        with *select* chosen."""
        if len(doc.cues) == len(self._shown):
            old_shown, old_marked = self._shown, self._marked
            self._shown, self._marked = doc.cues, overlaps
            for row, c in enumerate(doc.cues):
                if c is not old_shown[row] or (row in overlaps) != (row in old_marked):
                    self.dataChanged.emit(self.index(row), self.index(row))
        else:
            self.beginResetModel()
            self._shown, self._marked = doc.cues, overlaps
            self.endResetModel()
        self.select(select)

    def clear(self) -> None:
        self.beginResetModel()
        self._shown, self._marked, self._chosen = (), frozenset(), []
        self.endResetModel()

    # ── the chosen lines ─────────────────────────────────────────────
    def selected(self) -> list[int]:
        return list(self._chosen)

    def select(self, rows: Sequence[int]) -> None:
        """Choose *rows* (those that exist)."""
        wanted = sorted({r for r in rows if 0 <= r < len(self._shown)})
        if wanted == self._chosen:
            return
        before = set(self._chosen)
        self._chosen = wanted
        self._anchor = wanted[0] if wanted else None
        for row in before.symmetric_difference(wanted):
            self.dataChanged.emit(self.index(row), self.index(row), [_ROLE["chosen"]])
        self.selectionChanged.emit()
        self._on_select()

    @Slot(int, bool, bool)
    def click(self, row: int, ctrl: bool, shift: bool) -> None:
        """A row clicked (Ctrl: added or taken away; Shift: up to it)."""
        if shift and self._anchor is not None:
            lo, hi = sorted((self._anchor, row))
            anchor = self._anchor
            self.select(range(lo, hi + 1))
            self._anchor = anchor
        elif ctrl:
            rows = set(self._chosen) ^ {row}
            self.select(sorted(rows))
        else:
            self.select([row])

    @Slot(int)
    def step(self, by: int) -> None:
        """Up / Down: the line before or after the (first) chosen one."""
        if not self._shown:
            return
        at = self._chosen[0] if self._chosen else -1
        self.select([max(0, min(len(self._shown) - 1, at + by))])

    @Slot(result=int)
    def first(self) -> int:
        return self._chosen[0] if self._chosen else -1
