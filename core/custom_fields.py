"""core/custom_fields.py - what a person can set on each kind of custom-tab block
(core/custom_tabs.py), so a window can make the block's settings from it: each
field's key in the block's options, its label (a text key), what kind of input
it is, its starting value and, for a choice, its choices.  Also each kind's name,
the "Add a block" palette and the buttons a buttons block can have.  GUI-free."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

from core.custom_tabs import STARTER_COMMAND, STARTER_PYTHON, BlockKind, Button, Preview


@dataclass(frozen=True)
class Field:
    """One setting of a block (see the module's docstring).  *kind*: text, lines,
    code, int, float, bool, choice, ext, tool, action, buttons."""

    key: str
    label: str
    kind: str = "text"
    default: Any = ""
    choices: tuple[tuple[str, str], ...] = ()
    hint: str = ""  # a text key: a line under it


NAME = Field("name", "custom.field.name", hint="custom.field.name_hint")
LABEL = Field("label", "custom.field.label")

SOURCE_KINDS: Final = (
    ("video", "custom.kind.video"),
    ("audio", "custom.kind.audio"),
    ("image", "custom.kind.image"),
    ("any", "custom.kind.any"),
)
PREVIEW_SHOWS: Final = (
    (Preview.FRAME.value, "custom.preview.frame"),
    (Preview.PLAYER.value, "custom.preview.player"),
    (Preview.COMPARE.value, "custom.preview.compare"),
    (Preview.WAVEFORM.value, "custom.preview.waveform"),
    (Preview.INFO.value, "custom.preview.info"),
)
PREVIEW_OF: Final = (
    ("auto", "custom.preview.of_auto"),
    ("source", "custom.preview.of_source"),
    ("result", "custom.preview.of_result"),
)
#: the kinds of file a block may say it makes
EXTS: Final = (
    ".mp4",
    ".mkv",
    ".mov",
    ".webm",
    ".gif",
    ".mp3",
    ".m4a",
    ".wav",
    ".flac",
    ".png",
    ".jpg",
)
#: the sidebar sections a custom tab may sit in, by Category name
SECTIONS: Final = ("CUSTOM", "CUTTING", "SOCIAL", "AUDIO", "TRANSCODER", "VISUALS", "SETTINGS")

#: (button, its text key), in the order a buttons block shows them
BUTTONS: Final[tuple[tuple[Button, str], ...]] = (
    (Button.RUN, "custom.button.run"),
    (Button.PREVIEW, "custom.button.preview"),
    (Button.RUN_ONE, "custom.button.run_one"),
    (Button.OPEN_FOLDER, "custom.button.open_folder"),
    (Button.OPEN_RESULT, "custom.button.open_result"),
    (Button.COPY_COMMANDS, "custom.button.copy_commands"),
    (Button.CANCEL, "custom.button.cancel"),
)

#: each kind's name (a text key)
TITLES: Final[dict[BlockKind, str]] = {
    BlockKind.SOURCE: "custom.block.source",
    BlockKind.OUTPUT: "custom.block.output",
    BlockKind.TIME_RANGE: "custom.block.time_range",
    BlockKind.SLIDER: "custom.block.slider",
    BlockKind.NUMBER: "custom.block.number",
    BlockKind.CHOICE: "custom.block.choice",
    BlockKind.TEXT: "custom.block.text",
    BlockKind.CHECK: "custom.block.check",
    BlockKind.FILE: "custom.block.file",
    BlockKind.TOOL: "custom.block.tool",
    BlockKind.COMMAND: "custom.block.command",
    BlockKind.PYTHON: "custom.block.python",
    BlockKind.PREVIEW: "custom.block.preview",
    BlockKind.BUTTONS: "custom.block.buttons",
    BlockKind.NOTE: "custom.block.note",
    BlockKind.LOG: "custom.block.log",
}

#: what a person can set on each kind
FIELDS: Final[dict[BlockKind, tuple[Field, ...]]] = {
    BlockKind.SOURCE: (LABEL, Field("kind", "custom.field.kind", "choice", "video", SOURCE_KINDS)),
    BlockKind.OUTPUT: (LABEL, Field("ext", "custom.field.ext", "ext", ".mp4")),
    BlockKind.TIME_RANGE: (
        LABEL,
        Field("start", "custom.field.start", "text", "0"),
        Field("end", "custom.field.end", "text", ""),
    ),
    BlockKind.SLIDER: (
        LABEL,
        NAME,
        Field("low", "custom.field.low", "float", 0.0),
        Field("high", "custom.field.high", "float", 100.0),
        Field("step", "custom.field.step", "float", 1.0),
        Field("start", "custom.field.default", "float", 50.0),
    ),
    BlockKind.NUMBER: (
        LABEL,
        NAME,
        Field("start", "custom.field.default", "float", 0.0),
        Field("low", "custom.field.low", "float", -1e9),
        Field("high", "custom.field.high", "float", 1e9),
        Field("step", "custom.field.step", "float", 1.0),
    ),
    BlockKind.CHOICE: (
        LABEL,
        NAME,
        Field(
            "choices",
            "custom.field.choices",
            "lines",
            "fast\nmedium\nslow",
            hint="custom.field.choices_hint",
        ),
    ),
    BlockKind.TEXT: (LABEL, NAME, Field("start", "custom.field.default")),
    BlockKind.CHECK: (
        LABEL,
        NAME,
        Field("on", "custom.field.on_value", "text", "1"),
        Field("off", "custom.field.off_value", "text", "0"),
        Field("start", "custom.field.ticked", "bool", False),
    ),
    BlockKind.FILE: (LABEL, NAME),
    BlockKind.TOOL: (LABEL, Field("tool", "custom.field.tool", "tool", "rotate_flip")),
    BlockKind.COMMAND: (LABEL, Field("command", "custom.field.command", "code", STARTER_COMMAND)),
    BlockKind.PYTHON: (
        LABEL,
        Field("code", "custom.field.code", "code", STARTER_PYTHON),
        Field("ext", "custom.field.ext", "ext", ".mp4"),
        Field("timeout", "custom.field.timeout", "float", 0.0, hint="custom.field.timeout_hint"),
    ),
    BlockKind.PREVIEW: (
        LABEL,
        Field("show", "custom.field.show", "choice", Preview.FRAME.value, PREVIEW_SHOWS),
        Field("of", "custom.field.of", "choice", "auto", PREVIEW_OF),
    ),
    BlockKind.BUTTONS: (
        LABEL,
        Field(
            "buttons",
            "custom.field.buttons",
            "buttons",
            [Button.RUN.value, Button.OPEN_FOLDER.value],
        ),
        Field("block", "custom.field.run_one_block", "action", ""),
    ),
    BlockKind.NOTE: (LABEL, Field("text", "custom.field.text", "lines", "")),
    BlockKind.LOG: (LABEL, Field("lines", "custom.field.lines", "int", 8)),
}

#: the "Add a block" palette: (its section's text key, the kinds in it)
PALETTE: Final[tuple[tuple[str, tuple[BlockKind, ...]], ...]] = (
    ("custom.menu.files", (BlockKind.SOURCE, BlockKind.OUTPUT)),
    ("custom.menu.actions", (BlockKind.TOOL, BlockKind.COMMAND, BlockKind.PYTHON)),
    (
        "custom.menu.values",
        (
            BlockKind.SLIDER,
            BlockKind.NUMBER,
            BlockKind.CHOICE,
            BlockKind.TEXT,
            BlockKind.CHECK,
            BlockKind.FILE,
            BlockKind.TIME_RANGE,
        ),
    ),
    ("custom.menu.looks", (BlockKind.PREVIEW,)),
    ("custom.menu.controls", (BlockKind.BUTTONS, BlockKind.NOTE, BlockKind.LOG)),
)


def field(kind: BlockKind, key: str) -> Field | None:
    return next((f for f in FIELDS[kind] if f.key == key), None)


def option(block_kind: BlockKind, options: dict[str, Any], key: str) -> Any:
    """A block's option *key*, or its field's starting value."""
    if key in options:
        return options[key]
    found = field(block_kind, key)
    return found.default if found else ""


def defaults(kind: BlockKind) -> dict[str, Any]:
    """A new block's options: its fields' starting values (the empty ones left out)."""
    return {f.key: f.default for f in FIELDS[kind] if f.default not in ("", None)}


def typed(f: Field, text: object) -> Any:
    """*text* as field *f*'s kind of value (as typed, when it isn't a number)."""
    if f.kind in ("int", "float"):
        try:
            number = float(str(text))
        except ValueError:
            return f.default
        return int(number) if f.kind == "int" else number
    if f.kind == "bool":
        return bool(text) if not isinstance(text, str) else text.lower() in ("1", "true", "yes")
    return text
