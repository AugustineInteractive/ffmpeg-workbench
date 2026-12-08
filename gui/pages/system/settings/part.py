"""Settings: what every section's part is - its Vars (QML: ``part.vars.<name>``)
and a line saying how the last change went (``status``, with a ``tone``)."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, QObject, Signal

from gui.kit.var import Var


class Part(QObject):
    """One section of Settings (see the module's docstring)."""

    page_part = True
    statusChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._vars: dict[str, QObject] = {}
        self._status = ""
        self._tone = ""

    def __setattr__(self, name: str, value: Any) -> None:
        super().__setattr__(name, value)
        if isinstance(value, Var) and not name.startswith("__"):
            found: dict[str, QObject] | None = self.__dict__.get("_vars")
            if found is not None:
                found[name] = value

    def say(self, text: str, tone: str = "") -> None:
        """Show *text* under the section ("ok", "bad" or "" for its colour)."""
        self._status, self._tone = text, tone
        self.statusChanged.emit()

    @property
    def status_text(self) -> str:
        return self._status

    def _g_status(self) -> str:
        return self._status

    def _g_tone(self) -> str:
        return self._tone

    def _g_vars(self) -> dict[str, QObject]:
        return self._vars

    status = Property(str, _g_status, notify=statusChanged)  # type: ignore[assignment]
    tone = Property(str, _g_tone, notify=statusChanged)  # type: ignore[assignment]
    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]

    def on_show(self) -> None:
        """The section came into view (a part that measures something starts here)."""
