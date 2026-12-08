"""gui/shortcuts.py - the window's keyboard shortcuts.

Which key does what is core/hotkeys.py (and Settings > Hotkeys).  The window
hears only the keys nothing on the page used: a text box keeps the letters and
its editing keys, a button keeps Space and Enter, a time bar keeps , and . -
so typing never fires a shortcut.  A tool-wide key asks the open page for the
ability (a playhead, in/out marks, its main action) and does nothing when the
page hasn't got it; a tool's own keys come from its ``hotkey_actions()``.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from typing import Any

from PySide6.QtCore import Qt

from core import hotkeys
from core.hardware import launch_preview

NUDGE_SECONDS = 1.0

_SPECIAL: dict[int, str] = {
    Qt.Key.Key_Space.value: "Space",
    Qt.Key.Key_Return.value: "Enter",
    Qt.Key.Key_Enter.value: "Enter",
    Qt.Key.Key_Backspace.value: "Backspace",
    Qt.Key.Key_Escape.value: "Esc",
    Qt.Key.Key_Tab.value: "Tab",
    Qt.Key.Key_Backtab.value: "Tab",
    Qt.Key.Key_PageUp.value: "PageUp",
    Qt.Key.Key_PageDown.value: "PageDown",
    Qt.Key.Key_Delete.value: "Delete",
    Qt.Key.Key_Insert.value: "Insert",
    Qt.Key.Key_Home.value: "Home",
    Qt.Key.Key_End.value: "End",
    Qt.Key.Key_Left.value: "Left",
    Qt.Key.Key_Right.value: "Right",
    Qt.Key.Key_Up.value: "Up",
    Qt.Key.Key_Down.value: "Down",
    Qt.Key.Key_Pause.value: "Pause",
    Qt.Key.Key_Print.value: "PrintScreen",
    Qt.Key.Key_Menu.value: "Menu",
}
_MODIFIER_KEYS = frozenset(
    k.value
    for k in (
        Qt.Key.Key_Shift,
        Qt.Key.Key_Control,
        Qt.Key.Key_Alt,
        Qt.Key.Key_Meta,
        Qt.Key.Key_AltGr,
        Qt.Key.Key_CapsLock,
        Qt.Key.Key_NumLock,
        Qt.Key.Key_ScrollLock,
    )
)


def key_text(key: int, modifiers: int) -> str:
    """A Qt key press as core/hotkeys.py writes keys ("Ctrl+Shift+S", ",", "F5");
    "" for a modifier on its own."""
    if key in _MODIFIER_KEYS:
        return ""
    keypad = bool(modifiers & Qt.KeyboardModifier.KeypadModifier.value)
    if key in _SPECIAL:
        name = _SPECIAL[key]
        if keypad and key == Qt.Key.Key_Enter.value:
            name = "Num Enter"
    elif Qt.Key.Key_F1.value <= key <= Qt.Key.Key_F35.value:
        name = f"F{key - Qt.Key.Key_F1.value + 1}"
    elif 0x20 < key < 0x7F:
        name = chr(key).upper()
        if keypad:
            name = "Num " + name
    else:
        return ""
    return hotkeys.compose(
        name,
        ctrl=bool(modifiers & Qt.KeyboardModifier.ControlModifier.value),
        alt=bool(modifiers & Qt.KeyboardModifier.AltModifier.value),
        shift=bool(modifiers & Qt.KeyboardModifier.ShiftModifier.value),
    )


class Shortcuts:
    """*current()*: the page on show (None before one); *current_tool()*: its key;
    *globals_*: what the window-wide actions do."""

    def __init__(
        self,
        current: Callable[[], Any],
        current_tool: Callable[[], str | None],
        globals_: Mapping[str, Callable[[], object]],
    ) -> None:
        self._current = current
        self._current_tool = current_tool
        self.globals: dict[str, Callable[[], object]] = dict(globals_)
        self.tool_wide: dict[str, Callable[[], object]] = {
            "play": self.play_pause,
            "stop": self.stop,
            "go_start": self.go_start,
            "go_end": self.go_end,
            "back": lambda: self.nudge(-NUDGE_SECONDS),
            "forward": lambda: self.nudge(NUDGE_SECONDS),
            "back_10": lambda: self.nudge(-10 * NUDGE_SECONDS),
            "forward_10": lambda: self.nudge(10 * NUDGE_SECONDS),
            "frame_back": lambda: self.step(-1),
            "frame_forward": lambda: self.step(1),
            "second_back": lambda: self.step(-1, seconds=True),
            "second_forward": lambda: self.step(1, seconds=True),
            "mark_in": self.mark_in,
            "mark_out": self.mark_out,
            "render": self.render,
        }

    def press(self, key: str) -> bool:
        """Do what *key* does on the page on show; False when it does nothing here."""
        if not key:
            return False
        page = self._current()
        for aid in hotkeys.lookup(key, self._current_tool()):
            action = self._action(aid, page)
            if action is not None:
                action()
                return True
        return False

    def _action(self, aid: str, page: Any) -> Callable[[], object] | None:
        scope, name = aid.split(".", 1)
        if aid in self.globals:
            return self.globals[aid]
        if scope == "go":
            return None
        if scope == hotkeys.TOOLS:
            return self.tool_wide.get(name) if page is not None else None
        own = getattr(page, "hotkey_actions", None)
        if callable(own):
            actions = own()
            if isinstance(actions, Mapping):
                found: Any = actions.get(name)
                return found if callable(found) else None
        return None

    def _transport(self) -> Any:
        page = self._current()
        get = getattr(page, "transport", None)
        return get() if callable(get) else None

    # ── tool-wide actions ───────────────────────────────────────────────────
    def play_pause(self) -> None:
        """Space: the page's own play/pause, else a player at the playhead."""
        page = self._current()
        if page is None:
            return
        toggle = getattr(page, "toggle_play", None)
        if callable(toggle):
            toggle()
            return
        if getattr(page, "preview_proc", None) is not None:
            page.stop_preview()
            return
        path = getattr(page, "file_path", "") or getattr(getattr(page, "src_row", None), "path", "")
        if not isinstance(path, str) or not os.path.isfile(path):
            return
        transport = self._transport()
        page.preview_proc = launch_preview(
            path, start_time=transport.position if transport else 0.0
        )

    def stop(self) -> None:
        page = self._current()
        if page is not None:
            page.stop_preview()

    def mark_in(self) -> None:
        mark = getattr(self._current(), "mark_in", None)
        if callable(mark):
            mark()

    def mark_out(self) -> None:
        mark = getattr(self._current(), "mark_out", None)
        if callable(mark):
            mark()

    def go_start(self) -> None:
        if (t := self._transport()) is not None:
            t.seek(0.0)

    def go_end(self) -> None:
        if (t := self._transport()) is not None:
            t.seek(t.duration)

    def nudge(self, seconds: float) -> None:
        if (t := self._transport()) is not None:
            t.seek(min(max(0.0, t.position + seconds), t.duration or t.position + seconds))

    def step(self, frames: int, *, seconds: bool = False) -> None:
        """, and . (with Shift: a second): the page's own frame step, else the playhead."""
        page = self._current()
        own = getattr(page, "step_frames", None)
        if callable(own):
            fps = float(getattr(page, "fps", 0) or 30.0)
            own(frames * (round(fps) if seconds else 1))
            return
        if self._transport() is not None:
            self.nudge(frames * (1.0 if seconds else 1 / 30))

    def render(self) -> None:
        page = self._current()
        if page is not None:
            page.render()


def help_text(tool: str | None) -> str:
    """F1: the keys of the tool on show, the tool-wide ones and the global ones."""
    from core.i18n import t_or
    from core.tools import ToolId
    from gui.tools import tool_name

    def name_of(aid: str) -> str:
        if aid.startswith("go."):
            return t_or("hotkeys.go_to", "Open {tool}").format(tool=tool_name(ToolId(aid[3:])))
        return hotkeys.NAMES[aid]

    def scope_name(scope: str) -> str:
        return (
            hotkeys.SCOPE_NAMES[scope] if scope in hotkeys.SCOPE_NAMES else tool_name(ToolId(scope))
        )

    groups: list[tuple[str, list[str]]] = []
    if tool and tool in hotkeys.tool_scopes():
        groups.append((scope_name(tool), [a.id for a in hotkeys.in_scope(tool)]))
    groups.append((scope_name(hotkeys.TOOLS), [a.id for a in hotkeys.in_scope(hotkeys.TOOLS)]))
    everywhere = [a.id for a in hotkeys.in_scope(hotkeys.GLOBAL)]
    groups.append((scope_name(hotkeys.GLOBAL), [a for a in everywhere if not a.startswith("go.")]))
    groups.append((scope_name("go"), [a for a in everywhere if a.startswith("go.")]))
    out: list[str] = []
    for title, actions in groups:
        rows = [(" / ".join(hotkeys.keys_of(a)), name_of(a)) for a in actions if hotkeys.keys_of(a)]
        if rows:
            width = max(len(k) for k, _n in rows)
            out += [title.upper(), *(f"  {k.ljust(width)}   {n}" for k, n in rows), ""]
    out.append(t_or("hotkeys.change_them", "Change any of them in Settings > Hotkeys."))
    return "\n".join(out)
