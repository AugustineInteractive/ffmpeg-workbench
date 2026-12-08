"""
core/custom_tabs.py - tabs people make themselves, as data.

A custom tab is a :class:`TabDesign`: a name, an icon, the sidebar section it
sits in, and its *blocks* from top to bottom - where the file comes from and
where the result goes, values to type or slide, previews, buttons, notes, and
the *actions* that make the result: any tool of the app (set up in its own
window, as a step of the All-in-One Builder is), the person's own FFmpeg
command, or (for people who know Python, and only when turned on) their own
Python code.  Actions run in order, each one's result feeding the next, just
as the Builder's steps do (core/ops/chain.py).

Designs are kept in ``custom_tabs.json`` in the settings folder.  A tab's id
(``custom:<letters>``) is what favourites, recent tools and the Builder store,
so renaming a tab or moving it to another section never loses it.

The page that shows a design is gui/pages/custom/; this file stays GUI-free.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import shlex
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final, cast

from core import paths
from core.ops import chain

logger = logging.getLogger("crossfader.custom_tabs")

PREFIX: Final = "custom:"
FILE_NAME: Final = "custom_tabs.json"
VERSION: Final = 1
DEFAULT_ICON: Final = "🧩"
#: a new command block's command, and a new Python block's code
STARTER_COMMAND: Final = "-i {source} -c:v libx264 -crf 20 -c:a aac {output}"
STARTER_PYTHON: Final = (
    "# source, output, values, ffmpeg, ffprobe, run(), log(), progress()\n"
    "run([ffmpeg, '-y', '-i', source, '-vf', 'negate', '-c:a', 'copy', output])\n"
)


class BlockKind(StrEnum):
    """What a block is.  Stored in the designs: never rename a value."""

    # where the file comes from, and where the result goes
    SOURCE = "source"  # the main file ({source}); more as {source2}, {source3}...
    OUTPUT = "output"  # where the result is saved ({output})
    # values the actions use ({value:name})
    SLIDER = "slider"
    NUMBER = "number"
    CHOICE = "choice"
    TEXT = "text"
    CHECK = "check"
    FILE = "file"
    TIME_RANGE = "time_range"  # {start} and {end}
    # what makes the result, in order
    TOOL = "tool"  # one of the app's tools, set up in its own window
    COMMAND = "command"  # the person's own FFmpeg command
    PYTHON = "python"  # the person's own Python code (only when turned on)
    # looking at things
    PREVIEW = "preview"  # a frame, a player, before/after, the sound, the file's facts
    # doing things
    BUTTONS = "buttons"  # run, open the folder, show the commands...
    NOTE = "note"  # words of the person's own, to remember how the tab is used
    LOG = "log"  # what the actions said


#: The blocks that make the result, run in order.
ACTIONS: Final = frozenset({BlockKind.TOOL, BlockKind.COMMAND, BlockKind.PYTHON})
#: The blocks whose value the actions can use as {value:name}.
VALUES: Final = frozenset(
    {
        BlockKind.SLIDER,
        BlockKind.NUMBER,
        BlockKind.CHOICE,
        BlockKind.TEXT,
        BlockKind.CHECK,
        BlockKind.FILE,
    }
)


class Preview(StrEnum):
    """What a preview block shows."""

    FRAME = "frame"  # one frame, with a slider through the file
    PLAYER = "player"  # the file playing
    COMPARE = "compare"  # the source and the result, side by side
    WAVEFORM = "waveform"  # the sound
    INFO = "info"  # the file's facts (size, codecs, length...)


class Button(StrEnum):
    """What a button of a buttons block does."""

    RUN = "run"  # every action, in order, into the output
    RUN_ONE = "run_one"  # one action on its own (option "block": its uid)
    PREVIEW = "preview"  # the result of the actions on a few seconds, without saving
    OPEN_FOLDER = "open_folder"
    OPEN_RESULT = "open_result"
    COPY_COMMANDS = "copy_commands"  # the FFmpeg commands the run would use, to paste elsewhere
    CANCEL = "cancel"


def _uid() -> str:
    return uuid.uuid4().hex[:10]


@dataclass
class Block:
    """One block of a tab: its kind, its own id, and its settings (*options*)."""

    kind: BlockKind
    uid: str = field(default_factory=_uid)
    options: dict[str, Any] = field(default_factory=dict[str, Any])

    @property
    def name(self) -> str:
        """The name a value is used by in commands ({value:name}); "" when it has none."""
        return str(self.options.get("name", "")).strip()

    def to_json(self) -> dict[str, Any]:
        return {"kind": self.kind.value, "uid": self.uid, "options": dict(self.options)}

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Block:
        options: Any = data.get("options", {})
        kept: dict[str, Any] = (
            {str(k): v for k, v in cast("dict[Any, Any]", options).items()}
            if isinstance(options, dict)
            else {}
        )
        return cls(BlockKind(str(data["kind"])), str(data.get("uid") or _uid()), kept)


@dataclass
class TabDesign:
    """A custom tab: *category* is a sidebar section's name (core.tools.Category)."""

    id: str
    name: str
    icon: str = DEFAULT_ICON
    category: str = "CUSTOM"
    blurb: str = ""  # a sentence on what it's for (shown on Home and in search)
    blocks: list[Block] = field(default_factory=list[Block])

    def actions(self) -> list[Block]:
        return [b for b in self.blocks if b.kind in ACTIONS]

    def values(self) -> list[Block]:
        return [b for b in self.blocks if b.kind in VALUES]

    def sources(self) -> list[Block]:
        return [b for b in self.blocks if b.kind == BlockKind.SOURCE]

    def block(self, uid: str) -> Block | None:
        return next((b for b in self.blocks if b.uid == uid), None)

    @property
    def is_step(self) -> bool:
        """Usable as one step of the All-in-One Builder: one file in, actions, a file out."""
        return len(self.sources()) == 1 and bool(self.actions())

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "icon": self.icon,
            "category": self.category,
            "blurb": self.blurb,
            "blocks": [b.to_json() for b in self.blocks],
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> TabDesign:
        blocks: list[Block] = []
        for raw in data.get("blocks", []):
            try:
                blocks.append(Block.from_json(raw))
            except (KeyError, ValueError, TypeError):  # a block from a newer version: left out
                logger.warning("custom tab %s: a block could not be read: %r", data.get("id"), raw)
        tab_id = str(data.get("id") or new_id())
        return cls(
            tab_id if is_custom(tab_id) else new_id(),
            str(data.get("name") or "Custom tab"),
            str(data.get("icon") or DEFAULT_ICON),
            str(data.get("category") or "CUSTOM"),
            str(data.get("blurb") or ""),
            blocks,
        )


def new_id() -> str:
    return PREFIX + _uid()


def is_custom(key: object) -> bool:
    """*key* names a custom tab (a ToolId never starts like this)."""
    return isinstance(key, str) and key.startswith(PREFIX)


def starter(name: str, icon: str = DEFAULT_ICON, category: str = "CUSTOM") -> TabDesign:
    """A new tab, ready to use: a file in, an FFmpeg command, a file out, a
    preview, the Run buttons and a log - each can be changed or removed."""
    return TabDesign(
        new_id(),
        name,
        icon,
        category,
        blocks=[
            Block(BlockKind.SOURCE, options={"label": ""}),
            Block(BlockKind.PREVIEW, options={"show": Preview.FRAME.value}),
            Block(
                BlockKind.COMMAND,
                options={"command": STARTER_COMMAND},
            ),
            Block(BlockKind.OUTPUT, options={"ext": ".mp4"}),
            Block(
                BlockKind.BUTTONS,
                options={
                    "buttons": [
                        Button.RUN.value,
                        Button.PREVIEW.value,
                        Button.OPEN_FOLDER.value,
                        Button.CANCEL.value,
                    ]
                },
            ),
            Block(BlockKind.LOG),
        ],
    )


# ── keeping them ─────────────────────────────────────────────────────────────


def store_path() -> str:
    return os.path.join(paths.config_dir(), FILE_NAME)


def load(path: str | None = None) -> list[TabDesign]:
    """Every custom tab, in the order they were made ([] when there are none)."""
    path = path or store_path()
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        logger.warning("custom tabs: %s could not be read: %s", path, exc)
        return []
    raw: Any = cast("dict[str, Any]", data).get("tabs", []) if isinstance(data, dict) else []
    out: list[TabDesign] = []
    seen: set[str] = set()
    for item in cast("list[Any]", raw) if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        design = TabDesign.from_json(cast("dict[str, Any]", item))
        if design.id in seen:  # (a hand-edited file): keep both, the second under a new id
            design.id = new_id()
        seen.add(design.id)
        out.append(design)
    return out


def save(designs: Sequence[TabDesign], path: str | None = None) -> None:
    """Write every custom tab (to a new file first, so a crash never loses them)."""
    path = path or store_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(
            {"version": VERSION, "tabs": [d.to_json() for d in designs]},
            fh,
            ensure_ascii=False,
            indent=1,
        )
    os.replace(tmp, path)


def export_text(design: TabDesign) -> str:
    """One tab as text, to share (import it with :func:`import_text`)."""
    return json.dumps({"version": VERSION, "tab": design.to_json()}, ensure_ascii=False, indent=1)


def import_text(text: str) -> TabDesign:
    """A tab shared with :func:`export_text`, under a new id (ValueError when it isn't one)."""
    data: Any = json.loads(text)
    tab: Any = cast("dict[str, Any]", data).get("tab") if isinstance(data, dict) else None
    if not isinstance(tab, dict):
        raise ValueError("not a custom tab")
    design = TabDesign.from_json(cast("dict[str, Any]", tab))
    design.id = new_id()
    return design


def duplicate(design: TabDesign, name: str) -> TabDesign:
    copy = TabDesign.from_json(json.loads(json.dumps(design.to_json())))
    copy.id = new_id()
    copy.name = name
    for b in copy.blocks:
        b.uid = _uid()
    return copy


# ── the person's own FFmpeg command ──────────────────────────────────────────


class CommandError(ValueError):
    """Why a command can't be used (said to the person as it is)."""


_PLACE = re.compile(r"\{([a-z]+[0-9]*)(?::([^{}]*))?\}")
_PROGRAMS = ("ffmpeg", "ffprobe")


@dataclass(frozen=True)
class Filled:
    """A command ready for the chain: argv with :data:`chain.IN`/:data:`chain.OUT`
    in place of the file read and written, and the kind of file it makes."""

    argv: list[str]
    out_ext: str
    program: str  # "ffmpeg" or "ffprobe"


def placeholders(text: str) -> list[str]:
    """The placeholders a command uses ("source", "value:speed", "output:.gif"...)."""
    return [
        m.group(1) + (f":{m.group(2)}" if m.group(2) is not None else "")
        for m in _PLACE.finditer(text)
    ]


def fill_command(
    text: str,
    *,
    values: Mapping[str, str] | None = None,
    sources: Sequence[str] = (),
    start: str = "",
    end: str = "",
    default_ext: str = ".mp4",
) -> Filled:
    """The person's FFmpeg command *text*, filled in.

    ``{source}`` is the file the action reads (the one before it made, or the
    tab's main file); ``{source2}``, ``{source3}``... the tab's other files
    (*sources*); ``{output}`` the file it writes - ``{output:.gif}`` says what
    kind; ``{value:name}`` the value of a block named so; ``{start}`` and
    ``{end}`` a time range block's times.  The words are split as a shell
    would (quotes keep spaces), but nothing is run by a shell: only FFmpeg
    or ffprobe can be started.  A leading ``ffmpeg`` may be left out."""
    try:
        words = shlex.split(text.strip(), posix=True)
    except ValueError as exc:
        raise CommandError(f"The command's quotes don't match: {exc}") from exc
    if not words:
        raise CommandError("The command is empty.")
    program, words = _program(words)
    filler = _Filler(values or {}, sources, (start, end), default_ext)
    argv = [program, *(_PLACE.sub(filler.place, w) for w in words)]
    if program == "ffmpeg" and not filler.wrote:
        raise CommandError("The command must write {output} (where the result is saved).")
    return Filled(argv, filler.out_ext.lower(), program)


def _program(words: list[str]) -> tuple[str, list[str]]:
    """Which program the command runs, and its words after the program's name."""
    first = os.path.splitext(os.path.basename(words[0]))[0].lower()
    if first in _PROGRAMS:
        return first, words[1:]
    if not words[0].startswith(("-", "{")):
        raise CommandError(
            f"Only FFmpeg and ffprobe can run here, not {words[0]!r}. "
            "Start the command with its options (-i {source} ...)."
        )
    return "ffmpeg", words


class _Filler:
    """Fills one placeholder at a time, noting whether the output was written."""

    def __init__(
        self,
        values: Mapping[str, str],
        sources: Sequence[str],
        times: tuple[str, str],
        out_ext: str,
    ) -> None:
        self.values = values
        self.sources = sources
        self.start, self.end = times
        self.out_ext = out_ext
        self.wrote = False

    def place(self, m: re.Match[str]) -> str:
        key, arg = m.group(1), m.group(2)
        if key == "source":
            return chain.IN
        if key.startswith("source") and key[6:].isdigit():
            return self._source(key, int(key[6:]))
        if key == "output":
            self.wrote = True
            if arg:
                self.out_ext = arg if arg.startswith(".") else "." + arg
            return chain.OUT
        if key == "value":
            return self._value(arg)
        if key == "start":
            return self.start or "0"
        if key == "end":
            if not self.end:
                raise CommandError("{end} needs a time range block with an end.")
            return self.end
        raise CommandError(f"Unknown placeholder {m.group(0)}.")

    def _source(self, key: str, n: int) -> str:
        if not 2 <= n <= len(self.sources) + 1:
            raise CommandError(f"{{{key}}} needs a file block number {n}.")
        return self.sources[n - 2]

    def _value(self, name: str | None) -> str:
        if name is None or name.strip() not in self.values:
            known = ", ".join(sorted(self.values)) or "none"
            raise CommandError(f"No value named {name!r} (the tab's values: {known}).")
        return self.values[name.strip()]


def shown(argv: Sequence[str], source: str, output: str) -> str:
    """*argv* as the person reads it, with the real file names (quoted where needed)."""
    words = [source if a == chain.IN else output if a == chain.OUT else a for a in argv]
    return shlex.join(words)


# ── the person's own Python code ─────────────────────────────────────────────

#: What a Python block's code is given (and the one name it must not overwrite).
PYTHON_NAMES: Final = ("source", "output", "values", "ffmpeg", "ffprobe", "run", "log", "progress")


def python_runner() -> str:
    """The program a Python block runs in: the code is in a file, the inputs in JSON
    (argv[1], argv[2]), so nothing of the person's is ever pasted into code."""
    return (
        "import json, subprocess, sys\n"
        "_code_path, _args_path = sys.argv[1], sys.argv[2]\n"
        "with open(_args_path, encoding='utf-8') as _fh:\n"
        "    _a = json.load(_fh)\n"
        "def log(*parts):\n"
        "    print(*parts, flush=True)\n"
        "def progress(fraction):\n"
        "    print('@@progress ' + str(float(fraction)), flush=True)\n"
        "def run(args):\n"
        "    '''Run a program (a list of words, no shell): FFmpeg via ffmpeg, say.'''\n"
        "    return subprocess.run([str(a) for a in args], check=True).returncode\n"
        "_g = {'__name__': '__main__', 'source': _a['source'], 'output': _a['output'],\n"
        "      'values': _a['values'], 'ffmpeg': _a['ffmpeg'], 'ffprobe': _a['ffprobe'],\n"
        "      'run': run, 'log': log, 'progress': progress}\n"
        "with open(_code_path, encoding='utf-8') as _fh:\n"
        "    _src = _fh.read()\n"
        "exec(compile(_src, 'your code', 'exec'), _g)\n"
    )


def progress_of(line: str) -> float | None:
    """The fraction a Python block's ``progress(f)`` printed, or None for any other line."""
    if not line.startswith("@@progress "):
        return None
    with contextlib.suppress(ValueError):
        return min(1.0, max(0.0, float(line.split(" ", 1)[1])))
    return None
