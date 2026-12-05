"""Custom tabs' blocks: one class per kind of block (core.custom_tabs.BlockKind)."""

from __future__ import annotations

from core.custom_tabs import BlockKind
from tabs.custom.blocks.actions import CommandView, PythonView, ToolView
from tabs.custom.blocks.base import BlockView, Field
from tabs.custom.blocks.controls import ButtonsView, Doing, LogView, NoteView
from tabs.custom.blocks.inputs import OutputView, SourceView, TimeRangeView
from tabs.custom.blocks.looks import PreviewView
from tabs.custom.blocks.values import (
    CheckView,
    ChoiceView,
    FileValueView,
    NumberView,
    SliderView,
    TextView,
)

#: the class that shows each kind of block
VIEWS: dict[BlockKind, type[BlockView]] = {
    BlockKind.SOURCE: SourceView,
    BlockKind.OUTPUT: OutputView,
    BlockKind.TIME_RANGE: TimeRangeView,
    BlockKind.SLIDER: SliderView,
    BlockKind.NUMBER: NumberView,
    BlockKind.CHOICE: ChoiceView,
    BlockKind.TEXT: TextView,
    BlockKind.CHECK: CheckView,
    BlockKind.FILE: FileValueView,
    BlockKind.TOOL: ToolView,
    BlockKind.COMMAND: CommandView,
    BlockKind.PYTHON: PythonView,
    BlockKind.PREVIEW: PreviewView,
    BlockKind.BUTTONS: ButtonsView,
    BlockKind.NOTE: NoteView,
    BlockKind.LOG: LogView,
}

#: the "Add a block" menu: (its section's text key, the kinds in it)
MENU: tuple[tuple[str, tuple[BlockKind, ...]], ...] = (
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

__all__ = ["MENU", "VIEWS", "BlockView", "Doing", "Field"]
