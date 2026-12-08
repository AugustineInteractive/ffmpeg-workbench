"""
core/hotkeys.py - every keyboard shortcut: what it does, where it works, its
default keys and the person's own choices (Settings > Hotkeys).

Where a key works (its *scope*):

* ``global`` - everywhere in the window (open a file, jump to a tool...);
* ``tools`` - on any tool page that has the ability (play, mark in/out, render);
* a tool's id (``timeline``, ``trimmer``...) - only while that tool is open.

So a tool's own keys may repeat another tool's - and may take over a
``tools`` key on that page (Space plays the Timeline Editor's own preview) -
but never a ``global`` one.  Each action has up to two keys (a main one and
an alternative).

Keys are written the way people read them - ``Ctrl+Shift+S``, ``F5``,
``Space``, ``,`` - in the order Ctrl, Alt, Shift.  :func:`from_event` turns a
Tk key press into the same text, so matching is plain comparison.

The defaults stay away from the number pad and the Insert / Home / End /
Page Up / Page Down / Delete block: compact keyboards don't have them.
"""

from __future__ import annotations

import sys
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from core import settings
from core.i18n import Labels
from core.tools import Category, ToolId

GLOBAL: Final = "global"
TOOLS: Final = "tools"
SLOTS: Final = 2  # a main key and an alternative


@dataclass(frozen=True, slots=True)
class Action:
    id: str
    scope: str  # GLOBAL, TOOLS or a ToolId value
    keys: tuple[str, ...] = ()  # the defaults, at most SLOTS


def _a(aid: str, *keys: str) -> Action:
    scope = aid.split(".", 1)[0]
    scope = GLOBAL if scope == "go" else scope
    return Action(aid, scope, keys)


_GLOBALS: Final = (
    _a("global.open_file", "Ctrl+O"),
    _a("global.settings", "Ctrl+,"),
    _a("global.hotkeys", "Ctrl+Shift+K"),
    _a("global.find_tool", "Ctrl+F"),
    _a("global.help", "F1"),
    _a("global.start_page", "F2"),
    _a("global.home_page", "F3"),
    _a("global.back", "Alt+Left"),
    _a("global.forward", "Alt+Right"),
    _a("global.output_folder", "Ctrl+Shift+E"),
    _a("global.full_screen", "F11"),
    _a("global.quit", "Ctrl+Q"),
)
_TOOL_WIDE: Final = (
    _a("tools.play", "Space"),
    _a("tools.stop", "Esc"),
    _a("tools.go_start", "Ctrl+Left"),
    _a("tools.go_end", "Ctrl+Right"),
    _a("tools.back", "Left"),
    _a("tools.forward", "Right"),
    _a("tools.back_10", "Shift+Left"),
    _a("tools.forward_10", "Shift+Right"),
    _a("tools.frame_back", ","),
    _a("tools.frame_forward", "."),
    _a("tools.second_back", "<", ";"),
    _a("tools.second_forward", ">", ":"),
    _a("tools.mark_in", "I"),
    _a("tools.mark_out", "O"),
    _a("tools.render", "Ctrl+S", "Ctrl+Enter"),
)
#: a tool's own keys: the tool's page lists the same names in hotkey_actions()
_PER_TOOL: Final = (
    _a("timeline.play", "Space"),
    _a("timeline.split", "S"),
    _a("timeline.delete", "Backspace"),
    _a("timeline.undo", "Ctrl+Z"),
    _a("timeline.redo", "Ctrl+Y", "Ctrl+Shift+Z"),
    _a("timeline.add_text", "T"),
    _a("timeline.zoom_in", "=", "+"),
    _a("timeline.zoom_out", "-"),
    _a("timeline.new", "Ctrl+N"),
    _a("timeline.save", "Ctrl+Shift+S"),
    _a("timeline.to_main", "1"),
    _a("timeline.to_overlay", "2"),
    _a("timeline.to_music", "3"),
    _a("timeline.frame_back", ","),
    _a("timeline.frame_forward", "."),
    _a("timeline.copy", "Ctrl+C"),
    _a("timeline.paste", "Ctrl+V"),
    _a("timeline.duplicate", "Ctrl+D"),
    _a("timeline.ripple_delete", "Shift+Backspace"),
    _a("timeline.close_gaps", "G"),
    _a("timeline.detach_audio", "Ctrl+Shift+D"),
    _a("timeline.zoom_fit", "Shift+Z"),
    _a("trimmer.preview_selection", "P"),
    _a("trimmer.cut_mode", "M"),
    _a("splitter.add_clip", "A"),
    _a("splitter.equal_parts", "Shift+E"),
    _a("thumbnail.suggest", "G"),
    _a("youtube.paste_fetch", "Ctrl+Shift+V"),
    _a("youtube.batch", "B"),
    _a("youtube.history", "H"),
    _a("encode_queue.add", "Ctrl+Enter"),
    _a("encode_queue.cancel", "Backspace"),
    _a("encode_queue.clear_finished", "Shift+C"),
    _a("screen_recorder.start_stop", "F9"),
    _a("subtitle_editor.play", "Space"),
    _a("subtitle_editor.undo", "Ctrl+Z"),
    _a("subtitle_editor.redo", "Ctrl+Y", "Ctrl+Shift+Z"),
    _a("subtitle_editor.add_line", "A"),
    _a("subtitle_editor.split", "S"),
    _a("subtitle_editor.join", "J"),
    _a("subtitle_editor.delete", "Backspace"),
    _a("effects.play", "P"),
    _a("effects.next", "Ctrl+Down"),
    _a("effects.previous", "Ctrl+Up"),
)
#: jump-to-a-tool keys given by default (every tool has the action, most without a key)
_JUMPS: Final[dict[ToolId, str]] = {
    ToolId.TIMELINE_EDITOR: "Ctrl+1",
    ToolId.ALL_IN_ONE_BUILDER: "Ctrl+2",
    ToolId.QUICK_TRIMMER: "Ctrl+3",
    ToolId.VIDEO_DOWNLOADER: "Ctrl+4",
    ToolId.UNIVERSAL_DOWNSIZER: "Ctrl+5",
    ToolId.FORMAT_CONVERTER: "Ctrl+6",
    ToolId.AUTO_SUBTITLES: "Ctrl+7",
    ToolId.SPECIAL_EFFECTS: "Ctrl+8",
    ToolId.ENCODE_QUEUE: "Ctrl+9",
    ToolId.MEDIA_INSPECTOR: "Ctrl+0",
    ToolId.SCREEN_RECORDER: "Ctrl+Shift+R",
    ToolId.AUDIO_EXTRACTOR: "Ctrl+Shift+A",
    ToolId.PRO_GIF_MAKER: "Ctrl+Shift+G",
}


def _jumps() -> tuple[Action, ...]:
    from core import tools

    out: list[Action] = []
    for spec in tools.SPECS:
        if spec.category is Category.HIDDEN or spec.id is ToolId.SETTINGS:
            continue
        key = _JUMPS.get(spec.id)
        out.append(Action(f"go.{spec.id.value}", GLOBAL, (key,) if key else ()))
    return tuple(out)


ACTIONS: Final[tuple[Action, ...]] = (*_GLOBALS, *_jumps(), *_TOOL_WIDE, *_PER_TOOL)
BY_ID: Final[dict[str, Action]] = {a.id: a for a in ACTIONS}

#: saved as "action<TAB>key<TAB>alternative" lines, only for changed actions
HOTKEYS: Final = settings.Setting[list[str]]("hotkeys", [])


# ── the person's keys ─────────────────────────────────────────────────────────


@dataclass
class _State:
    """This module's state: set as the program runs (one object, no globals)."""

    cache: dict[str, tuple[str, ...]] | None = None


_state = _State()


def _chosen() -> dict[str, tuple[str, ...]]:
    if _state.cache is None:
        _state.cache = {}
        for line in HOTKEYS.get():
            aid, *keys = line.split("\t")
            if aid in BY_ID:
                _state.cache[aid] = tuple(normalise(k) for k in keys[:SLOTS])
    return _state.cache


def keys_of(aid: str) -> tuple[str, ...]:
    """*aid*'s keys (empty slots dropped)."""
    keys = _chosen().get(aid, BY_ID[aid].keys)
    return tuple(k for k in keys if k)


def slot(aid: str, i: int) -> str:
    keys = _chosen().get(aid, BY_ID[aid].keys)
    return keys[i] if i < len(keys) else ""


def label(aid: str) -> str:
    """The keys to show in a menu or a tooltip ("Ctrl+O"), "" when none."""
    keys = keys_of(aid)
    return keys[0] if keys else ""


def _save(chosen: dict[str, tuple[str, ...]]) -> None:
    lines = [
        "\t".join((aid, *keys))
        for aid, keys in chosen.items()
        if tuple(k for k in keys if k) != BY_ID[aid].keys
    ]
    HOTKEYS.set(lines)
    _state.cache = None


def assign(aid: str, i: int, key: str) -> list[str]:
    """Give *aid* the *key* in slot *i* ("" clears it).  Actions the key
    clashed with lose it; their ids are returned."""
    key = normalise(key)
    chosen = dict(_chosen())
    taken = clashes(aid, key) if key else []
    for other in taken:
        chosen[other] = tuple("" if k == key else k for k in _full(other))
    keys = list(_full(aid))
    keys[i] = key
    chosen[aid] = tuple(keys)
    _save(chosen)
    return taken


def _full(aid: str) -> tuple[str, ...]:
    keys = _chosen().get(aid, BY_ID[aid].keys)
    return tuple(keys) + ("",) * (SLOTS - len(keys))


def reset(aid: str | None = None) -> None:
    """Back to the default keys: one action, or every one."""
    if aid is None:
        HOTKEYS.set([])
        _state.cache = None
        return
    chosen = dict(_chosen())
    chosen.pop(aid, None)
    # its default keys may have been given to something else since
    for key in BY_ID[aid].keys:
        for other in clashes(aid, key):
            chosen[other] = tuple("" if k == key else k for k in _full(other))
    _save(chosen)


def forget_cache() -> None:
    """Settings were reloaded (or imported): read the keys again."""
    _state.cache = None


# ── clashes and lookups ───────────────────────────────────────────────────────


def overlaps(a: str, b: str) -> bool:
    """Do keys in scopes *a* and *b* fire at the same time?  A tool's own key
    takes over a ``tools`` key on its page, so that isn't a clash."""
    return a == b or GLOBAL in (a, b)


def clashes(aid: str, key: str) -> list[str]:
    """The other actions that *key* already does where *aid* works."""
    scope = BY_ID[aid].scope
    return [
        a.id for a in ACTIONS if a.id != aid and overlaps(scope, a.scope) and key in keys_of(a.id)
    ]


def lookup(key: str, tool: str | None) -> list[str]:
    """What *key* does with *tool* open, the first to try first: the tool's
    own action, then the tool-wide one, then the global one."""
    scopes: list[str] = []
    if tool is not None:
        scopes += [str(tool), TOOLS]
    scopes.append(GLOBAL)
    return [a.id for s in scopes for a in ACTIONS if a.scope == s and key in keys_of(a.id)]


def in_scope(scope: str) -> Iterable[Action]:
    return (a for a in ACTIONS if a.scope == scope)


def tool_scopes() -> list[str]:
    """The tools that have keys of their own, in the order listed."""
    out: list[str] = []
    for a in _PER_TOOL:
        if a.scope not in out:
            out.append(a.scope)
    return out


# ── key names ─────────────────────────────────────────────────────────────────

_NAMES: Final = {
    "comma": ",", "period": ".", "less": "<", "greater": ">", "semicolon": ";",
    "colon": ":", "slash": "/", "question": "?", "minus": "-", "underscore": "_",
    "equal": "=", "plus": "+", "bracketleft": "[", "bracketright": "]",
    "braceleft": "{", "braceright": "}", "backslash": "\\", "bar": "|",
    "apostrophe": "'", "quotedbl": '"', "grave": "`", "asciitilde": "~",
    "exclam": "!", "at": "@", "numbersign": "#", "dollar": "$", "percent": "%",
    "asciicircum": "^", "ampersand": "&", "asterisk": "*", "parenleft": "(",
    "parenright": ")", "space": "Space", "Return": "Enter", "KP_Enter": "Num Enter",
    "BackSpace": "Backspace", "Escape": "Esc", "Tab": "Tab", "ISO_Left_Tab": "Tab",
    "Prior": "PageUp", "Next": "PageDown", "Delete": "Delete", "Insert": "Insert",
    "Home": "Home", "End": "End", "Left": "Left", "Right": "Right", "Up": "Up",
    "Down": "Down", "Pause": "Pause", "Print": "PrintScreen", "Menu": "Menu",
}  # fmt: skip
#: typed with Shift on most keyboards: the character says it, so "Shift" isn't added
_SHIFTED: Final = frozenset('<>:?_+{}|"~!@#$%^&*()')
_MODIFIERS: Final = frozenset(
    (
        "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Meta_L",
        "Meta_R", "Super_L", "Super_R", "Hyper_L", "Hyper_R", "ISO_Level3_Shift",
        "ISO_Level5_Shift", "Caps_Lock", "Num_Lock", "Scroll_Lock", "Mode_switch",
    )
)  # fmt: skip
#: keys a compact keyboard may not have: never a default
AWKWARD: Final = frozenset(
    ("Insert", "Delete", "Home", "End", "PageUp", "PageDown", "Pause", "PrintScreen")
)


def key_name(keysym: str) -> str:
    """Tk's name for a key -> the name shown ("" for Shift, Ctrl and the like)."""
    if keysym in _MODIFIERS:
        return ""
    if keysym.startswith("KP_"):
        rest = keysym[3:]
        return "Num " + _NAMES.get(rest, rest)
    if len(keysym) == 1:
        return keysym.upper()
    return _NAMES.get(keysym, keysym)


def compose(name: str, *, ctrl: bool = False, alt: bool = False, shift: bool = False) -> str:
    if not name:
        return ""
    if name in _SHIFTED:
        shift = False
    mods = [m for m, on in (("Ctrl", ctrl), ("Alt", alt), ("Shift", shift)) if on]
    return "+".join((*mods, name))


def from_event(keysym: str, state: int) -> str:
    """A key press as text ("Ctrl+Shift+S"); "" for a modifier on its own."""
    alt_bit = 0x20000 if sys.platform == "win32" else 0x8
    shift = bool(state & 0x1) or keysym == "ISO_Left_Tab"
    return compose(key_name(keysym), ctrl=bool(state & 0x4), alt=bool(state & alt_bit), shift=shift)


def normalise(key: str) -> str:
    """Typed or stored text in the standard form ("shift+ctrl+s" -> "Ctrl+Shift+S")."""
    key = key.strip()
    if not key:
        return ""
    if key == "+":
        return "+"
    parts = key.split("+")
    if key.endswith("++"):  # "Ctrl++"
        parts = [*key[:-2].split("+"), "+"]
    mods = {p.strip().lower() for p in parts[:-1]}
    name = parts[-1].strip()
    name = name.upper() if len(name) == 1 else name
    named = {v.lower(): v for v in _NAMES.values()}
    name = named.get(name.lower(), name)
    return compose(
        name,
        ctrl=bool(mods & {"ctrl", "control"}),
        alt="alt" in mods,
        shift="shift" in mods,
    )


def is_plain(key: str) -> bool:
    """A key without Ctrl or Alt that isn't an F-key or Esc - typing would trigger it."""
    if key.startswith(("Ctrl+", "Alt+")) or "+Alt+" in key:
        return False
    base = key.removeprefix("Shift+")
    return not (base == "Esc" or (base.startswith("F") and base[1:].isdigit()))


#: what a text box does with these itself
TEXT_KEYS: Final = frozenset(
    {
        *(f"Ctrl+{k}" for k in "ACVXZY"),
        "Ctrl+Shift+Z", "Ctrl+Left", "Ctrl+Right", "Ctrl+Backspace", "Ctrl+Delete",
        "Shift+Left", "Shift+Right", "Ctrl+Shift+Left", "Ctrl+Shift+Right", "Ctrl+Home",
        "Ctrl+End", "Shift+Home", "Shift+End",
    }
)  # fmt: skip


# ── names ─────────────────────────────────────────────────────────────────────

NAMES: Final = Labels(
    "hotkeys.action",
    {
        "global.open_file": "Open a file",
        "global.settings": "Open Settings",
        "global.hotkeys": "Open Settings > Hotkeys",
        "global.find_tool": "Find a tool (the search box)",
        "global.help": "Show the keyboard shortcuts",
        "global.start_page": "Go to the Start page",
        "global.home_page": "Go to Home",
        "global.back": "Back to the tool before",
        "global.forward": "Forward again",
        "global.output_folder": "Open the output folder",
        "global.full_screen": "Full screen on / off",
        "global.quit": "Quit",
        "tools.play": "Play / stop a preview",
        "tools.stop": "Stop the preview",
        "tools.go_start": "Go to the start",
        "tools.go_end": "Go to the end",
        "tools.back": "Back 1 second",
        "tools.forward": "Forward 1 second",
        "tools.back_10": "Back 10 seconds",
        "tools.forward_10": "Forward 10 seconds",
        "tools.frame_back": "One frame back",
        "tools.frame_forward": "One frame forward",
        "tools.second_back": "Step one second back",
        "tools.second_forward": "Step one second forward",
        "tools.mark_in": "Set the IN point (start) at the playhead",
        "tools.mark_out": "Set the OUT point (end) at the playhead",
        "tools.render": "Start the render / export",
        "timeline.play": "Play / stop",
        "timeline.split": "Split the clip at the playhead",
        "timeline.delete": "Delete the chosen clip",
        "timeline.undo": "Undo",
        "timeline.redo": "Redo",
        "timeline.add_text": "Add a title at the playhead",
        "timeline.zoom_in": "Zoom in",
        "timeline.zoom_out": "Zoom out",
        "timeline.new": "New timeline",
        "timeline.save": "Save the project",
        "timeline.to_main": "Put the chosen media on the main track",
        "timeline.to_overlay": "Put the chosen media on the overlay track",
        "timeline.to_music": "Put the chosen media on the music track",
        "timeline.frame_back": "One frame back",
        "timeline.frame_forward": "One frame forward",
        "timeline.copy": "Copy the chosen clip",
        "timeline.paste": "Paste the copied clip at the playhead",
        "timeline.duplicate": "Duplicate the chosen clip",
        "timeline.ripple_delete": "Delete the chosen clip and close the gap",
        "timeline.close_gaps": "Close the gaps on the chosen clip's track",
        "timeline.detach_audio": "Move a video clip's sound to its own clip",
        "timeline.zoom_fit": "Zoom to fit the whole timeline",
        "trimmer.preview_selection": "Preview the selection",
        "trimmer.cut_mode": "Keep / cut out the selection",
        "splitter.add_clip": "Add a clip",
        "splitter.equal_parts": "Fill in equal parts",
        "thumbnail.suggest": "Suggest frames",
        "youtube.paste_fetch": "Paste a link and fetch it",
        "youtube.batch": "Show / hide batch downloads",
        "youtube.history": "Show / hide the history",
        "encode_queue.add": "Add the job to the queue",
        "encode_queue.cancel": "Cancel the chosen jobs",
        "encode_queue.clear_finished": "Clear finished jobs",
        "screen_recorder.start_stop": "Start / stop recording",
        "subtitle_editor.play": "Play / stop the chosen line",
        "subtitle_editor.undo": "Undo",
        "subtitle_editor.redo": "Redo",
        "subtitle_editor.add_line": "Add a line after the chosen one",
        "subtitle_editor.split": "Split the chosen line in two",
        "subtitle_editor.join": "Join the chosen lines",
        "subtitle_editor.delete": "Delete the chosen lines",
        "effects.play": "Play / stop the live preview",
        "effects.next": "Next effect",
        "effects.previous": "Previous effect",
    },
)
SCOPE_NAMES: Final = Labels(
    "hotkeys.scope",
    {
        GLOBAL: "Everywhere",
        "go": "Jump to a tool",
        TOOLS: "In every tool with a player",
    },
)
