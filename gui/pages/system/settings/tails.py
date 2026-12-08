"""Settings > Network: on Tails or Whonix, what this system does with the network -
and on Tails, letting downloads go direct for a session (not anonymous)."""

from __future__ import annotations

from PySide6.QtCore import Property, Signal, Slot

from core.i18n import t
from gui.kit import dialogs
from gui.pages.system.settings.part import Part


class TailsPart(Part):
    """*special*: "tails", "whonix", or "" (neither: nothing is shown)."""

    stateChanged = Signal()

    def __init__(self, special: str) -> None:
        super().__init__()
        self._special = special
        self._state = ""
        self._on = False
        if special == "tails":
            self.refresh()

    def _g_special(self) -> str:
        return self._special

    def _g_state(self) -> str:
        return self._state

    def _g_on(self) -> bool:
        return self._on

    special = Property(str, _g_special, constant=True)  # type: ignore[assignment]
    state = Property(str, _g_state, notify=stateChanged)  # type: ignore[assignment]
    on = Property(bool, _g_on, notify=stateChanged)  # type: ignore[assignment]

    @Slot()
    def refresh(self) -> None:
        from core import tails

        self._on = tails.direct_enabled()
        if self._on:
            self._state = "Direct downloads are ON for this session (not anonymous)."
        else:
            issues = tails.problems()
            self._state = (
                "Available - needs your administration password."
                if not issues
                else "Not available right now:\n• " + "\n• ".join(issues)
            )
        self.stateChanged.emit()

    @Slot(result=bool)
    def askToEnable(self) -> bool:
        """Before the password is asked: True when it may be (it's possible, and the
        person agreed to go without Tor)."""
        from core import tails

        issues = tails.problems()
        if issues:
            dialogs.showinfo(t("advanced_settings.tails"), "\n\n".join(issues))
            return False
        return dialogs.askyesno(
            t("advanced_settings.not_anonymous"),
            t("advanced_settings.downloads_will_connect_directly_not_through_tor"),
        )

    @Slot(str, bool, result=str)
    def enable(self, password: str, remember: bool) -> str:
        """Turn direct downloads on: "" when done, else why not."""
        from core import tails

        done, text = tails.enable(password, remember)
        if not done:
            return text
        self.refresh()
        dialogs.showinfo(t("advanced_settings.tails"), text)
        return ""

    @Slot()
    def disable(self) -> None:
        from core import tails

        tails.disable()
        self.refresh()
