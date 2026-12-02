"""
tabs/kit/hotkey_names.py - hotkeys as people read them: what each action is
called, where it works, and the F1 list (core/hotkeys.py has the keys).
"""

from __future__ import annotations

from core import hotkeys as hk
from core.i18n import t_or
from core.tools import ToolId
from tabs.kit import labels


def name_of(aid: str) -> str:
    """What the action does, in the current language."""
    if aid.startswith("go."):
        tool = labels.tool(ToolId(aid[3:]))
        return t_or("hotkeys.go_to", "Open {tool}").format(tool=tool)
    return hk.NAMES[aid]


def scope_name(scope: str) -> str:
    """Where a group of keys works ("Everywhere", "Quick Trimmer"...)."""
    if scope in hk.SCOPE_NAMES:
        return hk.SCOPE_NAMES[scope]
    return labels.tool(ToolId(scope))


def _lines(actions: list[str]) -> list[str]:
    rows = [(" / ".join(hk.keys_of(a)), name_of(a)) for a in actions if hk.keys_of(a)]
    width = max((len(k) for k, _n in rows), default=0)
    return [f"  {k.ljust(width)}   {n}" for k, n in rows]


def shortcuts_help(tool: ToolId | None) -> str:
    """F1: the keys of the tool on show, the tool-wide ones and the global ones."""
    groups: list[tuple[str, list[str]]] = []
    if tool is not None and tool.value in hk.tool_scopes():
        groups.append((scope_name(tool.value), [a.id for a in hk.in_scope(tool.value)]))
    groups.append((scope_name(hk.TOOLS), [a.id for a in hk.in_scope(hk.TOOLS)]))
    everywhere = [a.id for a in hk.in_scope(hk.GLOBAL)]
    groups.append((scope_name(hk.GLOBAL), [a for a in everywhere if not a.startswith("go.")]))
    groups.append((scope_name("go"), [a for a in everywhere if a.startswith("go.")]))
    out: list[str] = []
    for title, actions in groups:
        lines = _lines(actions)
        if lines:
            out += [title.upper(), *lines, ""]
    out.append(t_or("hotkeys.change_them", "Change any of them in Settings > Hotkeys."))
    return "\n".join(out)
