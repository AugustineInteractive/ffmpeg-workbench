"""
shell/shortcuts.py - the window's keyboard shortcuts.

Which key does what is core/hotkeys.py (and Settings > Hotkeys).  A
tool-wide key asks the open page for one ability from tabs/kit/contracts.py
(a playhead, in/out marks, a main action) and does nothing when the page
doesn't have it; a tool's own keys come from its hotkey_actions().  Plain
keys never fire while a person types into a box, nor Space / Enter while a
button has the focus (they press it).
"""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable, Mapping
from tkinter import ttk

from core import hotkeys
from core.hardware import launch_preview
from core.tools import ToolId
from tabs import framestep
from tabs.kit.contracts import (
    HasHotkeys,
    HasTransport,
    MarksIn,
    MarksOut,
    Previewing,
    Renderable,
    Transport,
)

#: Boxes people type into: plain keys (and the text-editing Ctrl keys) are theirs.
_TEXT_BOXES = (tk.Entry, tk.Text, tk.Spinbox, ttk.Entry, ttk.Combobox, ttk.Spinbox)
#: Focus on one of these means the person is typing or pressing: leave the keys alone.
_TYPING = (
    tk.Entry,
    tk.Text,
    tk.Spinbox,
    tk.Listbox,
    ttk.Entry,
    ttk.Combobox,
    ttk.Spinbox,
    tk.Button,
    ttk.Button,
    tk.Checkbutton,
    ttk.Checkbutton,
    tk.Radiobutton,
    ttk.Radiobutton,
)  # a slider is fine
NUDGE_SECONDS = 1.0

#: every kind of box people type into; Ctrl+A selects all of it in each
_TEXT_CLASSES = ("Entry", "TEntry", "TCombobox", "Spinbox", "TSpinbox", "Text")


def select_all_with_ctrl_a(window: tk.Misc) -> None:
    """Ctrl+A selects everything in any text box, as on Windows (Tk on Linux
    makes it "go to the start of the line"), so a link or a name can be
    replaced or deleted in one go."""
    for cls in _TEXT_CLASSES:
        for key in ("<Control-a>", "<Control-A>"):
            window.bind_class(cls, key, "event generate %W <<SelectAll>>; break")


class Shortcuts:
    """Every hotkey (core/hotkeys.py) on *window*: one key handler looks the
    press up for the page on show (*current()* / *current_tool()*) and runs
    the page's own action, the tool-wide one or the global one from *globals*."""

    def __init__(
        self,
        window: tk.Tk,
        current: Callable[[], tk.Misc | None],
        stop_previews: Callable[[], object],
        *,
        current_tool: Callable[[], ToolId | None] = lambda: None,
        globals_: Mapping[str, Callable[[], object]] | None = None,
    ) -> None:
        self._window = window
        self._current = current
        self._current_tool = current_tool
        self._stop_previews = stop_previews
        self.globals: dict[str, Callable[[], object]] = dict(globals_ or {})
        self.tool_wide: dict[str, Callable[[], object]] = {
            "play": self.play_pause,
            "stop": stop_previews,
            "go_start": self.go_start,
            "go_end": self.go_end,
            "back": lambda: self.nudge(-NUDGE_SECONDS),
            "forward": lambda: self.nudge(NUDGE_SECONDS),
            "back_10": lambda: self.nudge(-10 * NUDGE_SECONDS),
            "forward_10": lambda: self.nudge(10 * NUDGE_SECONDS),
            "frame_back": lambda: framestep.on_key(window, None, -1),
            "frame_forward": lambda: framestep.on_key(window, None, 1),
            "second_back": lambda: framestep.on_key(window, None, -1, True),
            "second_forward": lambda: framestep.on_key(window, None, 1, True),
            "mark_in": self.mark_in,
            "mark_out": self.mark_out,
            "render": self.render,
        }
        window.bind("<KeyPress>", self.on_key)
        select_all_with_ctrl_a(window)

    def on_key(self, event: tk.Event[tk.Misc]) -> str | None:
        key = hotkeys.from_event(str(event.keysym), int(event.state))
        if not key or self._leave_to_widget(key):
            return None
        return "break" if self.press(key) else None

    def press(self, key: str) -> bool:
        """Do what *key* does on the page on show; False when it does nothing here."""
        tool = self._current_tool()
        page = self._current()
        for aid in hotkeys.lookup(key, tool):
            action = self._action(aid, page)
            if action is not None:
                action()
                return True
        return False

    def _action(self, aid: str, page: tk.Misc | None) -> Callable[[], object] | None:
        scope, name = aid.split(".", 1)
        if aid in self.globals:
            return self.globals[aid]
        if scope == "go":
            return None
        if scope == hotkeys.TOOLS:
            return self.tool_wide.get(name) if page is not None else None
        if isinstance(page, HasHotkeys):
            return page.hotkey_actions().get(name)
        return None

    def _leave_to_widget(self, key: str) -> bool:
        """Typing in a box, or a button that Space / Enter presses: the key is theirs."""
        try:
            focus = self._window.focus_get()
        except (KeyError, tk.TclError):  # focus is in one of Tk's own windows
            return False
        if focus is None:
            return False
        if focus.winfo_toplevel() is not self._window:
            return True  # a dialog has the keyboard
        if isinstance(focus, _TEXT_BOXES):
            return hotkeys.is_plain(key) or key in hotkeys.TEXT_KEYS
        if isinstance(focus, _TYPING):
            return key in ("Space", "Enter") or (
                isinstance(focus, tk.Listbox) and key in ("Up", "Down")
            )
        return False

    def _transport(self) -> Transport | None:
        page = self._current()
        return page.transport() if isinstance(page, HasTransport) else None

    # ── Actions (public so tests and menus can use them) ──────────────────────
    def play_pause(self) -> None:
        """Space: open a preview player at the playhead, or close the one playing."""
        page = self._current()
        if page is None:
            return
        if isinstance(page, Previewing) and getattr(page, "preview_proc", None) is not None:
            page.stop_preview()
            return
        path = getattr(page, "file_path", "")
        if not isinstance(path, str) or not os.path.isfile(path):
            return
        transport = self._transport()
        player = launch_preview(path, start_time=transport.position if transport else 0.0)
        if isinstance(page, Previewing):
            page.preview_proc = player  # type: ignore[attr-defined]  - BaseTab declares it

    def mark_in(self) -> None:
        page = self._current()
        if isinstance(page, MarksIn):
            page.mark_in()

    def mark_out(self) -> None:
        page = self._current()
        if isinstance(page, MarksOut):
            page.mark_out()

    def go_start(self) -> None:
        if (t := self._transport()) is not None:
            t.seek(0.0)

    def go_end(self) -> None:
        if (t := self._transport()) is not None:
            t.seek(t.duration)

    def nudge(self, seconds: float) -> None:
        if (t := self._transport()) is not None:
            t.seek(min(max(0.0, t.position + seconds), t.duration or t.position + seconds))

    def render(self) -> None:
        page = self._current()
        if isinstance(page, Renderable):
            page.render()
