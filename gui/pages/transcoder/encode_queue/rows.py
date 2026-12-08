"""gui/pages/transcoder/encode_queue/rows.py - the render queue as a list model
(the Encode Queue's ListView): one row per job, kept in step with
core/queue_manager.py - a job that changes is updated in place, so the list
neither flickers nor jumps back to the top while jobs run."""

from __future__ import annotations

import os
import time
from typing import Any

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Qt,
    QTimer,
    Signal,
    Slot,
)

from core.queue_manager import RenderQueueManager, RenderTask
from core.queue_view import elapsed_text, progress_text

ROLES = (
    "taskId",
    "status",
    "name",
    "output",
    "elapsed",
    "progress",
    "fraction",
    "selected",
    "waiting",
    "canRetry",
)
_ROLE = {name: Qt.ItemDataRole.UserRole + 1 + i for i, name in enumerate(ROLES)}

Index = QModelIndex | QPersistentModelIndex


def row_of(task: RenderTask, selected: str) -> dict[str, Any]:
    """One job as its row shows it."""
    elapsed = ""
    if task.started_at:
        elapsed = elapsed_text((task.finished_at or time.time()) - task.started_at)
    return {
        "taskId": task.id,
        "status": str(task.status),
        "name": task.name,
        "output": os.path.basename(task.output_path) if task.output_path else "-",
        "elapsed": elapsed,
        "progress": progress_text(task, bars=False),
        "fraction": (
            1.0 if task.status == "done" else -1.0 if task.fraction is None else task.fraction
        ),
        "selected": task.id == selected,
        "waiting": task.status == "pending",
        "canRetry": task.status in ("failed", "cancelled", "skipped"),
    }


class QueueRows(QAbstractListModel):
    """Every job in the render queue, in its order; :attr:`selected` is the chosen one."""

    page_part = True
    selectionChanged = Signal()

    def __init__(self, queue: RenderQueueManager) -> None:
        super().__init__()
        self._queue = queue
        self._rows: list[dict[str, Any]] = []
        self.selected = ""
        self._ticker = QTimer(self)  # running jobs' elapsed time moves on
        self._ticker.setInterval(1000)
        self._ticker.timeout.connect(self.refresh)

    # ── the model ──────────────────────────────────────────────────────────
    def rowCount(self, parent: Index | None = None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self._rows)

    def data(self, index: Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        for name, value in _ROLE.items():
            if value == role:
                return self._rows[index.row()][name]
        return None

    def roleNames(self) -> dict[int, QByteArray]:
        return {value: QByteArray(name.encode()) for name, value in _ROLE.items()}

    # ── keeping in step with the queue ─────────────────────────────────────
    def refresh(self) -> None:
        tasks = self._queue.get_all_tasks()
        rows = [row_of(task, self.selected) for task in tasks]
        if [r["taskId"] for r in rows] != [r["taskId"] for r in self._rows]:
            self.beginResetModel()
            self._rows = rows
            self.endResetModel()
        else:
            changed = [i for i, (a, b) in enumerate(zip(self._rows, rows, strict=True)) if a != b]
            self._rows = rows
            if changed:
                self.dataChanged.emit(self.index(min(changed)), self.index(max(changed)))
        running = any(task.status == "active" for task in tasks)
        if running and not self._ticker.isActive():
            self._ticker.start()
        elif not running:
            self._ticker.stop()

    def ids(self) -> list[str]:
        return [r["taskId"] for r in self._rows]

    def names(self) -> list[str]:
        return [r["name"] for r in self._rows]

    def row(self, task_id: str) -> dict[str, Any]:
        return next((r for r in self._rows if r["taskId"] == task_id), {})

    # ── choosing ────────────────────────────────────────────────────────────
    @Slot(str)
    def select(self, task_id: str) -> None:
        self.selected = task_id
        self.refresh()
        self.selectionChanged.emit()

    def _g_selected(self) -> str:
        return self.selected

    current = Property(str, _g_selected, notify=selectionChanged)  # type: ignore[assignment]


__all__ = ["QObject", "QueueRows"]
