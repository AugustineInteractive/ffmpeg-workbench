"""Settings: the Hotkeys section - every action, where it works and its keys (a
main one and an alternative), changed by pressing the new key.

A key already doing something where the action works is offered back: use it
here (the other action loses it) or keep things as they are.  A tool's own key
may repeat another tool's, or take over a tool-wide key on that tool - only keys
that would fire together count as a clash."""

from __future__ import annotations

from PySide6.QtCore import Property, Signal, Slot

from core import hotkeys as hk
from core.i18n import t_or
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.keys import key_text
from gui.kit.var import StringVar
from gui.pages.system.settings.part import Part
from gui.tools import tool_name


def name_of(aid: str) -> str:
    """What the action does, in the current language."""
    if aid.startswith("go."):
        return t_or("hotkeys.go_to", "Open {tool}").format(tool=tool_name(ToolId(aid[3:])))
    return hk.NAMES[aid]


def scope_name(scope: str) -> str:
    """Where a group of keys works ("Everywhere", "Quick Trimmer"...)."""
    if scope in hk.SCOPE_NAMES:
        return hk.SCOPE_NAMES[scope]
    return tool_name(ToolId(scope))


def groups() -> list[tuple[str, list[str]]]:
    """(where they work, [action ids]) - everywhere, the jumps, every tool, each tool."""
    everywhere = [a.id for a in hk.in_scope(hk.GLOBAL)]
    out = [
        (scope_name(hk.GLOBAL), [a for a in everywhere if not a.startswith("go.")]),
        (scope_name("go"), [a for a in everywhere if a.startswith("go.")]),
        (scope_name(hk.TOOLS), [a.id for a in hk.in_scope(hk.TOOLS)]),
    ]
    out += [(scope_name(s), [a.id for a in hk.in_scope(s)]) for s in hk.tool_scopes()]
    return out


class HotkeysPart(Part):
    """The list of actions and their keys (QML: ``rows``; ``chosen`` is the one picked)."""

    rowsChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.search_var = StringVar()
        self._rows: list[dict[str, object]] = []
        self._chosen = ""
        self.search_var.trace_add("write", lambda *_: self.fill())
        self.fill()

    def fill(self) -> None:
        """(Re)list every action that matches the search."""
        query = self.search_var.get().strip().lower()
        rows: list[dict[str, object]] = []
        for title, actions in groups():
            found = [(a, name_of(a), hk.slot(a, 0), hk.slot(a, 1)) for a in actions]
            if query:
                found = [r for r in found if query in f"{title} {r[1]} {r[2]} {r[3]}".lower()]
            if not found:
                continue
            rows.append({"group": True, "id": "", "name": title, "key": "", "alt": ""})
            rows += [
                {"group": False, "id": aid, "name": name, "key": key, "alt": alt}
                for aid, name, key, alt in found
            ]
        self._rows = rows
        self.rowsChanged.emit()

    def row(self, aid: str) -> dict[str, object] | None:
        """*aid*'s row as listed now (None: not listed)."""
        return next((r for r in self._rows if r["id"] == aid), None)

    def _g_rows(self) -> list[dict[str, object]]:
        return self._rows

    def _g_chosen(self) -> str:
        return self._chosen

    def _s_chosen(self, aid: str) -> None:
        if aid != self._chosen and (aid == "" or aid in hk.BY_ID):
            self._chosen = aid
            self.rowsChanged.emit()

    rows = Property("QVariantList", _g_rows, notify=rowsChanged)  # type: ignore[assignment]
    chosen = Property(str, _g_chosen, _s_chosen, notify=rowsChanged)  # type: ignore[assignment]

    @Slot(str, result=str)
    def actionName(self, aid: str) -> str:
        return name_of(aid) if aid in hk.BY_ID else ""

    @Slot(int, int, result=str)
    def keyName(self, key: int, modifiers: int) -> str:
        """A press in the key catcher, as text ("" for Shift and the like)."""
        return key_text(key, modifiers)

    # ── changing ─────────────────────────────────────────────────────────────
    @Slot(str, int, str, result=bool)
    def setKey(self, aid: str, slot: int, key: str) -> bool:
        """Give *aid* the *key*, asking first when it is already in use there."""
        return self.set_key(aid, slot, key)

    def set_key(self, aid: str, slot: int, key: str) -> bool:
        taken = hk.clashes(aid, key) if key else []
        if taken:
            others = "\n".join(
                f"  • {name_of(o)}  ({scope_name(hk.BY_ID[o].scope)})" for o in taken
            )
            if not dialogs.askyesno(
                t_or("hotkeys.in_use_title", "Key already used"),
                t_or(
                    "hotkeys.in_use",
                    '{key} already does this:\n{others}\n\nUse it for "{action}" instead?',
                ).format(key=key, others=others, action=name_of(aid)),
            ):
                return False
        hk.assign(aid, slot, key)
        self.fill()
        return True

    @Slot()
    def clear(self) -> None:
        if self._chosen:
            for slot in range(hk.SLOTS):
                hk.assign(self._chosen, slot, "")
            self.fill()

    @Slot()
    def resetOne(self) -> None:
        if self._chosen:
            hk.reset(self._chosen)
            self.fill()

    @Slot()
    def resetAll(self) -> None:
        if dialogs.askyesno(
            t_or("hotkeys.reset_all", "All defaults"),
            t_or("hotkeys.reset_all_ask", "Put every key back as it came?"),
        ):
            hk.reset()
            self.fill()
